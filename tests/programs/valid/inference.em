// Type inference for variable declarations.
fn half(n: int) -> int { return n / 2; }

fn main() {
    let a = 10;              // int
    let b = a > 5;           // bool
    let c = "text";          // string
    let d = half(a) + 1;     // int from a call
    let e = [1, 2, 3];       // [int; 3]
    let f = [true; 2];       // [bool; 2]
    print(a, b, c, d, e[2], f[1]);
    let x: int;              // explicit type, default value 0
    let y: bool;             // default false
    print(x, y);
}
