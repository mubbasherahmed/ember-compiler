// expect-runtime: division by zero (line 6)
fn divide(a: int, b: int) -> int { return a / b; }

fn main() {
    print(divide(10, 2));
    print(10 % (5 - 5));
    print("not reached");
}
