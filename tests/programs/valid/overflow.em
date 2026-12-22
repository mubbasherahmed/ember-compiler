// 64-bit integers wrap around (two's complement); INT_MIN / -1 is defined.
fn main() {
    let max = 9223372036854775807;
    let min = -9223372036854775808;
    print(max + 1 == min);
    print(min - 1 == max);
    print(min / -1 == min);
    print(min % -1);
    print(max * 2);
}
