#include <stdio.h>
#include <stdlib.h>

int main(void) {
    int n;
    if (scanf("%d", &n) != 1 || n <= 0) return 0;

    long long *a = (long long *)malloc((size_t)n * sizeof(long long));
    if (!a) return 1;

    for (int i = 0; i < n; i++) {
        scanf("%lld", &a[i]);
    }

    long long best = 0;
    for (int i = 0; i < n; i++) {
        for (int j = i + 1; j < n; j++) {
            long long diff = a[i] - a[j];
            if (diff < 0) diff = -diff;
            if (diff > best) best = diff;
        }
    }

    printf("%lld\n", best);
    free(a);
    return 0;
}
