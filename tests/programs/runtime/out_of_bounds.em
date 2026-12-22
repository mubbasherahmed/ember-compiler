// expect-runtime: array index out of bounds (line 7)
fn main() {
    let a = [1, 2, 3];
    for i in 0..3 {
        print(a[i]);
    }
    a[0 - 1] = 7;
}
