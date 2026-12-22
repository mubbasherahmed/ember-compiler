// expect-runtime: array index out of bounds (line 2)
fn get(a: [int; 4], i: int) -> int { return a[i]; }

fn main() {
    let a = [10, 20, 30, 40];
    print(get(a, 3));
    print(get(a, -1));
}
