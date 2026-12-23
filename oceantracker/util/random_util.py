import math

import numpy as np

from oceantracker.util.numba_util import njitOT

# Random variates for numba code, drawn from numba's generator, ie. np.random inside njit code,
# so seeded by the setting "use_random_seed", and per thread in parallel code.


@njitOT
def binomial(n, p):
    # number of successes in n independent trials, each with probability p, n >= 0, 0 <= p <= 1
    # numba's np.random.binomial is not used: it only has the inversion algorithm, whose time grows with n,
    # and when p**n underflows it splits n by repeated n >>= 2 and drops the remainder, ie. draws from fewer than n trials.
    # This is numpy's algorithm (legacy random_binomial), inversion when n*min(p, 1-p) <= 30, else BTPE,
    # which takes the same time for any n
    if n <= 0 or p <= 0.: return np.int64(0)
    if p >= 1.: return np.int64(n)
    if p <= 0.5: return _binomial_p_leq_half(n, p)
    return np.int64(n) - _binomial_p_leq_half(n, 1. - p)


@njitOT
def _binomial_p_leq_half(n, p):
    if n * p <= 30.: return _binomial_inversion(n, p)
    return _binomial_btpe(n, p)


@njitOT
def _binomial_inversion(n, p):
    # sequential search of the cumulative distribution, for p <= 0.5 and n*p <= 30, so q**n >= exp(-42) does not underflow
    q = 1. - p
    qn = math.exp(n * math.log1p(-p))  # log1p for accuracy when p is tiny and n huge
    np_ = n * p
    bound = min(float(n), np_ + 10. * math.sqrt(np_ * q + 1.))  # restart if the search runs this far
    x = 0
    px = qn
    u = np.random.random()
    while u > px:
        x += 1
        if x > bound:
            x = 0
            px = qn
            u = np.random.random()
        else:
            u -= px
            px = ((n - x + 1) * p * px) / (x * q)
    return np.int64(x)


@njitOT
def _binomial_btpe(n, p):
    # BTPE algorithm, Kachitvichyanukul and Schmeiser (1988) Binomial random variate generation,
    # Communications of the ACM 31(2), 216-222, as in numpy's random_binomial_btpe, for p <= 0.5 and n*p > 30
    # accept-reject using a triangle, two parallelograms and two exponential tails over the distribution
    # numbers are held as float64, which are exact for whole numbers up to 2**53
    r = p
    q = 1. - r
    fm = n * r + r
    m = math.floor(fm)  # mode
    p1 = math.floor(2.195 * math.sqrt(n * r * q) - 4.6 * q) + 0.5
    xm = m + 0.5
    xl = xm - p1
    xr = xm + p1
    c = 0.134 + 20.5 / (15.3 + m)
    a = (fm - xl) / (fm - xl * r)
    laml = a * (1. + a / 2.)
    a = (xr - fm) / (xr * q)
    lamr = a * (1. + a / 2.)
    p2 = p1 * (1. + 2. * c)
    p3 = p2 + c / laml
    p4 = p3 + c / lamr
    nrq = n * r * q

    while True:
        u = np.random.random() * p4
        v = np.random.random()

        if u <= p1:
            # triangle, accept at once
            return np.int64(math.floor(xm - p1 * v + u))

        if u <= p2:
            # parallelograms
            x = xl + (u - p1) / c
            v = v * c + 1. - abs(m - x + 0.5) / p1
            if v > 1.: continue
            y = math.floor(x)
        elif u <= p3:
            # left exponential tail
            if v == 0.: continue
            y = math.floor(xl + math.log(v) / laml)
            if y < 0.: continue
            v = v * (u - p2) * laml
        else:
            # right exponential tail
            if v == 0.: continue
            y = math.floor(xr - math.log(v) / lamr)
            if y > n: continue
            v = v * (u - p3) * lamr

        k = abs(y - m)
        if k <= 20. or k >= nrq / 2. - 1.:
            # few terms, so accept or reject using the ratio f(y)/f(m) evaluated term by term
            s = r / q
            a = s * (n + 1.)
            f = 1.
            if m < y:
                i = m + 1.
                while i <= y:
                    f *= a / i - s
                    i += 1.
            elif m > y:
                i = y + 1.
                while i <= m:
                    f /= a / i - s
                    i += 1.
            if v > f: continue
            return np.int64(y)

        # squeeze on log(f(y)/f(m))
        rho = (k / nrq) * ((k * (k / 3. + 0.625) + 0.16666666666666666) / nrq + 0.5)
        t = -k * k / (2. * nrq)
        if v == 0.: return np.int64(y)  # log(v) = -inf < t - rho
        A = math.log(v)
        if A < t - rho: return np.int64(y)
        if A > t + rho: continue

        # final test, log(f(y)/f(m)) using Stirling's formula
        x1 = y + 1.
        f1 = m + 1.
        z = n + 1. - m
        w = n - y + 1.
        bound = (xm * math.log(f1 / x1) + (n - m + 0.5) * math.log(z / w) + (y - m) * math.log(w * r / (x1 * q))
                 + _stirling_correction(f1) + _stirling_correction(z) + _stirling_correction(x1) + _stirling_correction(w))
        if A > bound: continue
        return np.int64(y)


@njitOT
def _stirling_correction(x):
    x2 = x * x
    return (13680. - (462. - (132. - (99. - 140. / x2) / x2) / x2) / x2) / x / 166320.
