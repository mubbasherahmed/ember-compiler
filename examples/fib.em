// Recursive Fibonacci.
fn fib(n: int) -> int {
    if n < 2 {
        return n;
    }
    return fib(n - 1) + fib(n - 2);
}

fn main() {
    for i in 0..15 {
        print("fib", i, "=", fib(i));
    }
}
