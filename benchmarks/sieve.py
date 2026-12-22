N = 10_000_000
composite = [False] * N
count = 0
for n in range(2, N):
    if composite[n]:
        continue
    count += 1
    m = n * n
    while m < N:
        composite[m] = True
        m += n
print(count)
