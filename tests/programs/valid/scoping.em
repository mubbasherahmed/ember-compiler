// Block scoping and shadowing.
fn main() {
    let x = 1;
    {
        let x = 2;
        print("inner", x);
        {
            let x = x * 10;   // the initializer sees the outer x
            print("innermost", x);
        }
        x += 1;
        print("inner again", x);
    }
    print("outer", x);
    for i in 0..2 {
        let x = i + 100;
        print("loop", x);
    }
    let i = 7;
    print("after loop", i, x);
}
