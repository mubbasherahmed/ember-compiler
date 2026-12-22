// expect: function 'sign' may reach its end without returning a value
fn sign(n: int) -> int {
    if n > 0 { return 1; } else if n < 0 { return -1; }
}
fn main() { }
