// expect: 6:11: semantic error: undefined variable 'inner'
fn main() {
    {
        let inner = 1;
    }
    print(inner);
}
