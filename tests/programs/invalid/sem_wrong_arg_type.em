// expect: argument 2 of 'add' must be int, found string
fn add(a: int, b: int) -> int { return a + b; }
fn main() { print(add(1, "two")); }
