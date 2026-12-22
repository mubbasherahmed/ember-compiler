N = 300


def fill(m, seed):
    x = seed
    for i in range(len(m)):
        x = (x * 1103515245 + 12345) % 2147483648
        m[i] = x % 100


def multiply(a, b, c):
    n = N
    for i in range(n):
        for j in range(n):
            s = 0
            for k in range(n):
                s += a[i * n + k] * b[k * n + j]
            c[i * n + j] = s


a = [0] * (N * N)
b = [0] * (N * N)
c = [0] * (N * N)
fill(a, 1)
fill(b, 2)
multiply(a, b, c)
checksum = 0
for v in c:
    checksum = (checksum * 31 + v) % 1000000007
print(checksum)
