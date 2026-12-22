// expect: argument 1 of 'f' must be [int; 3], found [int; 2]
fn f(a: [int; 3]) { }
fn main() {
    let a = [1, 2];
    f(a);
}
