#include <stdio.h>

int main(void) {
    int n;
    if (scanf("%d", &n) != 1 || n <= 0) return 0;

    long long x, mn = 0, mx = 0;
    for (int i = 0; i < n; i++) {
        scanf("%lld", &x);
        if (x < mn) mn = x;
        if (x > mx) mx = x;
    }

    printf("%lld\n", mx - mn);
    return 0;
}
