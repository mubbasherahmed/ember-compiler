// expect: cannot assign to loop variable 'i'
fn main() {
    for i in 0..3 { i = 5; }
}
