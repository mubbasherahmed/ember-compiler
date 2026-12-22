import re

import llvmlite.binding as llvm

from ember import driver

FIB = """
fn fib(n: int) -> int {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}
fn main() -> int { return fib(10); }
"""


def test_generated_ir_is_valid_and_uses_stack_slots():
    ir_text = driver.compile_to_ir(FIB)
    assert "define internal i64 @\"em.fib\"(i64" in ir_text
    assert "alloca" in ir_text           # variables start in memory ...
    mod = driver.to_llvm_module(ir_text, 0)
    mod.verify()


def test_mem2reg_removes_stack_slots_at_O2():
    stats0 = driver.ir_stats(driver.to_llvm_module(driver.compile_to_ir(FIB), 0))
    stats2 = driver.ir_stats(driver.to_llvm_module(driver.compile_to_ir(FIB), 2))
    assert stats0.allocas > 0
    assert stats2.allocas == 0           # ... and are promoted to SSA registers
    assert stats2.instructions < stats0.instructions


def test_constant_program_folds_to_a_constant():
    src = "fn main() -> int { let x = 6; let y = 7; return x * y; }"
    ir2 = str(driver.to_llvm_module(driver.compile_to_ir(src), 2))
    assert "ret i32 42" in ir2


def test_jit_returns_main_result():
    mod = driver.to_llvm_module(driver.compile_to_ir(FIB), 2)
    assert driver.run_jit(mod, 2) == 55


def test_short_circuit_uses_phi():
    src = "fn main() { let a = 1; let b = a > 0 && a < 5; print(b); }"
    assert re.search(r"phi\s+i1", driver.compile_to_ir(src))


def test_bounds_check_and_division_check_call_panic():
    src = "fn main() { let a = [1, 2]; let i = 1; print(a[i] / i); }"
    ir_text = driver.compile_to_ir(src)
    assert ir_text.count("@\"ember_rt_panic\"") >= 3  # declaration + two checks


def test_triple_normalization():
    assert driver.normalize_triple("x86_64-w64-mingw32") == "x86_64-w64-windows-gnu"
    assert driver.normalize_triple("x86_64-pc-linux-gnu") == "x86_64-pc-linux-gnu"
