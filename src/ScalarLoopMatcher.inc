// A bounded semantic description shared by trip collection and rewriting.
// Instruction prototypes specify opcode/operand roles, never input bytes.
struct ScalarLoopShape {
  std::map<unsigned, unsigned> Registers;
  unsigned CompareIndex = 0;
  bool SeparateMultiplyAdd = false;
};

static MCInst decodeScalarPrototype(BinaryContext &BC,
                                    std::initializer_list<uint8_t> Bytes) {
  MCInst Inst;
  uint64_t Size;
  if (BC.DisAsm->getInstruction(
          Inst, Size, ArrayRef<uint8_t>(Bytes.begin(), Bytes.size()), 0, nulls()) !=
          MCDisassembler::Success || Size != Bytes.size())
    report_fatal_error("cannot decode scalar-loop instruction prototype");
  return Inst;
}

static bool hasCanonicalScalarCFI(const BinaryFunction &F) {
  auto Safe = [](const MCCFIInstruction &I) {
    switch (I.getOperation()) {
    case MCCFIInstruction::OpDefCfa:
    case MCCFIInstruction::OpDefCfaRegister:
      return I.getRegister() == 7 || I.getRegister() == 6;
    case MCCFIInstruction::OpDefCfaOffset:
    case MCCFIInstruction::OpAdjustCfaOffset:
    case MCCFIInstruction::OpOffset:
    case MCCFIInstruction::OpRestore:
    case MCCFIInstruction::OpRememberState:
    case MCCFIInstruction::OpRestoreState:
    case MCCFIInstruction::OpGnuArgsSize:
      return true;
    default:
      return false;
    }
  };
  for (auto I = F.cie_begin(); I != F.cie_end(); ++I)
    if (!Safe(*I))
      return false;
  for (const auto &I : F.getFDEProgram())
    if (!Safe(I))
      return false;
  return true;
}

// Reject explicit live-out uses before a complete overwrite. Do not assume an
// ABI to call every register dead at RET. The transformation additionally keeps
// at least one complete original tail iteration on every exit path. Thus its
// final column scratch (including any implicit return value) is restored to the
// original value. The local exit check is an additional conservative restriction.
static bool hasSafeScalarScratch(BinaryContext &BC, BinaryBasicBlock &Loop,
                                 unsigned Scratch32, unsigned Scratch64) {
  const BitVector Aliases = BC.MIB->getAliases(Scratch64);
  const unsigned Count = BC.MRI->getNumRegs();
  BitVector Reads(Count), Writes(Count);
  BC.MIB->getUsedRegs(Loop.getInstructionAtIndex(0), Reads);
  BC.MIB->getWrittenRegs(Loop.getInstructionAtIndex(0), Writes);
  Reads &= Aliases;
  if (Reads.any() || !Writes[Scratch32])
    return false;

  std::vector<BinaryBasicBlock *> Work;
  std::set<BinaryBasicBlock *> Seen;
  for (auto *Succ : Loop.successors())
    if (Succ != &Loop)
      Work.push_back(Succ);
  while (!Work.empty()) {
    auto *Block = Work.back();
    Work.pop_back();
    if (!Seen.insert(Block).second)
      continue;
    bool DefinedOrReturned = false;
    for (const MCInst &Inst : *Block) {
      if (BC.MIB->isCFI(Inst))
        continue;
      if (BC.MIB->isCall(Inst) || BC.MIB->isIndirectBranch(Inst))
        return false;
      Reads.reset();
      Writes.reset();
      BC.MIB->getUsedRegs(Inst, Reads);
      BC.MIB->getWrittenRegs(Inst, Writes);
      Reads &= Aliases;
      if (Reads.any())
        return false;
      // x86 GPR writes of 32 bits also define the high 32 bits as zero.
      if (Writes[Scratch32] || Writes[Scratch64] || BC.MIB->isReturn(Inst)) {
        DefinedOrReturned = true;
        break;
      }
    }
    if (!DefinedOrReturned) {
      if (Block->succ_size() == 0)
        return false;
      for (auto *Succ : Block->successors())
        Work.push_back(Succ);
    }
  }
  return true;
}

static bool matchScalarLoop(BinaryContext &BC, BinaryFunction &F,
                            BinaryBasicBlock &B, bool EnableMulAdd,
                            ScalarLoopShape &Shape) {
  if (!F.isSimple() || !hasCanonicalScalarCFI(F) || B.succ_size() != 2)
    return false;
  const bool Separate = B.size() == 7;
  if (B.size() != 6 && !(EnableMulAdd && Separate))
    return false;
  auto &Branch = B.getInstructionAtIndex(B.size() - 1);
  if (!BC.MIB->isConditionalBranch(Branch) ||
      BC.MIB->getCondCode(Branch) != 5 ||
      BC.MIB->getTargetSymbol(Branch) != B.getLabel())
    return false;
  bool Self = false;
  for (auto *Succ : B.successors())
    Self |= Succ == &B;
  if (!Self)
    return false;

  auto Dec = [&](std::initializer_list<uint8_t> Bytes) {
    return decodeScalarPrototype(BC, Bytes);
  };
  std::vector<MCInst> Pattern;
  if (Separate) {
    // ci[j] -> col; x[col] -> product; a[j] * product; ++j;
    // accumulator += product; compare j and end. Each FP rounding is retained.
    Pattern = {Dec({0x8b, 0x14, 0x87}),
               Dec({0xf2, 0x0f, 0x10, 0x04, 0xd6}),
               Dec({0xf2, 0x41, 0x0f, 0x59, 0x04, 0xc0}),
               Dec({0x48, 0x83, 0xc0, 0x01}),
               Dec({0xf2, 0x0f, 0x58, 0xc8}), Dec({0x48, 0x39, 0xc1})};
  } else {
    Pattern = {Dec({0x8b, 0x14, 0x87}),
               Dec({0xc4, 0xc1, 0x7b, 0x10, 0x04, 0xc0}),
               Dec({0x48, 0x83, 0xc0, 0x01}),
               Dec({0xc4, 0xe2, 0xf9, 0xb9, 0x0c, 0xd6}),
               Dec({0x48, 0x39, 0xc1})};
  }
  std::map<unsigned, unsigned> Map;
  for (unsigned K = 0; K < Pattern.size(); ++K) {
    const auto &Reference = Pattern[K];
    MCInst Actual = B.getInstructionAtIndex(K);
    if (K + 1 == Pattern.size() &&
        Actual.getOpcode() == Reference.getOpcode() &&
        Actual.getNumOperands() == 2 &&
        Map.count(Reference.getOperand(1).getReg()) &&
        Actual.getOperand(0).isReg() &&
        Actual.getOperand(0).getReg() == Map[Reference.getOperand(1).getReg()])
      std::swap(Actual.getOperand(0), Actual.getOperand(1));
    if (Actual.getOpcode() != Reference.getOpcode() ||
        Actual.getNumOperands() != Reference.getNumOperands())
      return false;
    for (unsigned O = 0; O < Reference.getNumOperands(); ++O) {
      const auto &X = Reference.getOperand(O);
      const auto &Y = Actual.getOperand(O);
      if (X.isReg() && Y.isReg()) {
        unsigned XR = X.getReg(), YR = Y.getReg();
        if (!XR || !YR) {
          if (XR != YR)
            return false;
          continue;
        }
        if (BC.MIB->getRegSize(XR) != BC.MIB->getRegSize(YR))
          return false;
        if (Map.count(XR) && Map[XR] != YR)
          return false;
        Map[XR] = YR;
      } else if (!X.isImm() || !Y.isImm() || X.getImm() != Y.getImm()) {
        return false;
      }
    }
  }
  const unsigned Ref32 = Pattern[0].getOperand(0).getReg();
  const unsigned Ref64 = BC.MIB->getAliasSized(Ref32, 8);
  if (!Map.count(Ref64) || BC.MIB->getAliasSized(Map[Ref32], 8) != Map[Ref64])
    return false;
  const unsigned SP = Dec({0x48, 0x89, 0xe1}).getOperand(1).getReg();
  const unsigned FP = Dec({0x48, 0x89, 0xe9}).getOperand(1).getReg();
  std::map<unsigned, unsigned> Roles;
  for (auto [Reference, Actual] : Map) {
    unsigned WideReference = BC.MIB->getRegSize(Reference) <= 8
                                 ? BC.MIB->getAliasSized(Reference, 8)
                                 : Reference;
    unsigned WideActual = BC.MIB->getRegSize(Actual) <= 8
                              ? BC.MIB->getAliasSized(Actual, 8)
                              : Actual;
    if (WideActual == SP || WideActual == FP ||
        (Roles.count(WideActual) && Roles[WideActual] != WideReference))
      return false;
    Roles[WideActual] = WideReference;
  }
  if (!hasSafeScalarScratch(BC, B, Map[Ref32], Map[Ref64]))
    return false;
  Shape.Registers = std::move(Map);
  Shape.CompareIndex = Pattern.size() - 1;
  Shape.SeparateMultiplyAdd = Separate;
  return true;
}
