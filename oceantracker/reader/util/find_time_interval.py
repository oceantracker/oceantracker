
# find the hindcast time step, strictly before the given time for use in interpolation
# done two was to ensure they are correct based on test below if __name__ ==...
import numpy as np
from numba import njit
from oceantracker.util import numba_util
from time import perf_counter

def find_index_strictly_less_than(time_coord: np.ndarray, time: float):
    # find index in time coord that is strictly before "time"
    if time <= time_coord[1]: return 0  # edge case
    #general case
    return np.searchsorted(time_coord, time, side='left') - 1 # searchsorted gives insertion index

@njit()
def check_index_finder(time_coord, time):
    # find first time_coord strictly less than  less time
    for n in range(1,time_coord.size-1):
        if time_coord[n] >= time:
           break
    return n - 1

@njit
def find_last_less_than(x, x_val):
    # old version used in OT, has bug
    # find first value just less than x_val in 1D array x
    n = 0
    for n in range(x.size-1):
        if x[n+1] > x_val:
           break
    return n

if __name__ == "__main__":

    M=2*10**4
    reps=100
    x = np.random.rand(M)
    x = np.append(0, np.cumsum(x))
    x=x/x[-1]  # 0-1 x value
    xq= np.random.rand(reps)
    xq[:3] =x[:3]
    xq[3:6] = x[-4:-1]

    out= np.zeros((reps,),np.int32)

    Fs=[check_index_finder, find_index_strictly_less_than, find_last_less_than]
    for nf, F in  enumerate(Fs):
        F(x, xq[0]) # compile
        xs = [x.copy() for n in range(reps)]
        xqs = xq.copy()

        t0 = perf_counter()
        for n_reps in range(reps):
            out[n_reps] =F(xs[n_reps],xqs[n_reps])
        t= perf_counter()-t0
        if nf == 0: out_ref = out.copy()

        print(F.__name__,'\t\t', t*10**3/reps , 'msec per call, bad=',np.count_nonzero(np.abs(out-out_ref)>0),out[:8])
    print(xq[:8])
    print(x[:8])






