import sys
from time import perf_counter

import numba
import numpy as np
from numba.core.caching import NullCache

prange = numba.prange # shortcut for other code to use

# dict of pointer to all njitOT and njitOTparallel decorated functions
# used to record info about and tweak keyward arfs of njit  after decorator is used, eg cache
# keyed by module + qualified name, so same named static methods of different classes in one module are all kept
numba_func_info={}

# disk caching of compiled code, set per run by tweak_njit_decorator_kwargs_to_user_settings
# and also applied when a function is decorated, so modules imported later in a run
# and jit functions defined inside other functions get the run's setting
_use_disk_cache = False

def _register(func, num_func):
    if hasattr(func,'__name__'):
        # record numba version of the function
        key = func.__module__ + '.' + func.__qualname__
        numba_func_info[key] = num_func
    _apply_disk_cache_setting(num_func)
    return num_func

def _apply_disk_cache_setting(f):
    if len(f.signatures) > 0: return # already compiled, so cache setting has no effect

    if _use_disk_cache:
        f.enable_caching()
    elif not isinstance(f._cache, NullCache):
        # numba has no public way to turn caching off, so restore the dispatcher's default null cache
        f._cache = NullCache()

def njitOT(func):
    # add ability to inspect the functions after compilation at end for SIMD code
    return _register(func, numba.njit(func))

def njitOTparallel(func):
    # add ability to inspect the functions after compilation at end for SIMD code
    return _register(func, numba.njit(parallel=True, nogil=True)(func))

# a function to tweak thread number anywhere in OT  code
def set_num_threads(n_threads):
    numba.set_num_threads(n_threads)

def disk_cache_used(settings):
    # numba's cache index ignores the boundscheck debug option, so debug runs must not read or write the cache,
    # otherwise they load code built without bounds checks, or write bounds checked code later normal runs load
    return bool(settings['NUMBA_cache_code']) and not settings['debug']

def tweak_njit_decorator_kwargs_to_user_settings(settings):
    # tweak numbas njit decorators kwargs to reflect users settings
    # after the njit decorator has been applied when they were imported
    global _use_disk_cache
    _use_disk_cache = disk_cache_used(settings)
    for f in numba_func_info.values():
        _apply_disk_cache_setting(f)

def config_numba_environment_and_random_seed(settings, msg_logger, caller = None):
    # set numba environment after numba has been imported

    numba.config.FUNCTION_CACHE_SIZE = settings['NUMBA_function_cache_size']

    if settings['debug']:
        numba.config.DEVELOPER_MODE = 1
        numba.config.BOUNDSCHECK  = 1
        numba.config.FULL_TRACEBACKS = 1

    # maxium threads used
    from psutil import cpu_count
    physical_cores=cpu_count( logical=False)
    max_threads = max(physical_cores, 1)
    max_threads = max_threads if settings['processors'] is None else settings['processors']
    settings['processors'] = max_threads
    numba.config.NUMBA_DEFAULT_NUM_THREADS = max_threads
    set_num_threads(max_threads)

    msg_logger.hori_line()
    msg_logger.msg(f'Numba setup: applied settings, max threads = {max_threads}, physical cores = {physical_cores}',
                    caller = caller ,
                    hint=f" cache code = {disk_cache_used(settings)}")
    if settings['NUMBA_cache_code'] and settings['debug']:
        msg_logger.msg('Setting "NUMBA_cache_code" is ignored when "debug" is True, code is compiled fresh with bounds checking',
                       caller=caller, note=True)

    msg_logger.hori_line()
    if settings['use_random_seed']:
            np.random.seed(0)  # set numpy
            set_seed(0) # set numba seed which is different from numpys
            msg_logger.msg('Using numpy.random.seed(0),seed_numba_random(0) makes results reproducible (only use for testing developments give the same results!)',
             caller=caller,warning=True)


@njitOT
def set_seed(value):
    np.random.seed(value)


@njitOT
def find_last_less_than(x, x_val):
    # find first value just less than x_val in 1D array x
    n = 0
    for n in range(x.size-1):
        if x[n+1] > x_val:
           break
    return n


def get_numba_func_info(si):
    d = dict( config={key: val for key, val in numba.config.__dict__.items()
                   if not key.startswith('_') and type(val) in [None, int, str, float] },
             modules={}     )
    from numba.misc.numba_sysinfo import get_sysinfo
    d['sysinfo']= get_sysinfo()
    max_complies =0

    for name, func in numba_func_info.items():

        if hasattr(func, 'signatures'):  # only code that has been compiled has a sig
            # qualified name, eg class.method, so cannot split module from key
            mod, fname = func.py_func.__module__, func.py_func.__qualname__
            stats= func.stats
            fd = dict(cache_path=stats.cache_path, signatures=[] )

            for nsig, sig  in enumerate(list(func.signatures)):
                p = dict(signature = str(sig),
                            cache_hits= int(func.stats.cache_hits[sig]), cache_misses= func.stats.cache_misses[sig])
                max_complies = max(max_complies, p['cache_misses'])
                #if p['cache_misses'] > 0: print('debug', name,max_complies) # see if any not compiled
                p['simd_instructions'],code= count_simd_intructions(func, sig=nsig)
                #p['code'] = code
                fd['signatures'].append(p)

            if mod not in d['modules']: d['modules'][mod] = {}
            d['modules'][mod][fname] = fd

    if  max_complies > 1:
        si.msg_logger.msg('Some number code was complied more than once, slowing performance',strong_warning=True,
                      hint = f'increase numba memory caches size using setting "NUMBA_function_cache_size", current size={si.settings.NUMBA_function_cache_size} kB')
    d['modules'] = {key : d['modules'][key] for key in  sorted(d['modules'].keys())}

    return d

avx_instructions ='vmovapd|vmulpd|vaddpd|vsubpd|vfmadd213pd|vfmadd231pd|vfmadd132pd|vmulsd|vaddsd|vmosd|vsubsd|vbroadcastss|vbroadcastsd|vblendpd|vshufpd|vroundpd|vroundsd|vxorpd|vfnmadd231pd|vfnmadd213pd|vfnmadd132pd|vandpd|vmaxpd|vmovmskpd|vcmppd|vpaddd|vbroadcastf128|vinsertf128|vextractf128|vfmsub231pd|vfmsub132pd|vfmsub213pd|vmaskmovps|vmaskmovpd|vpermilps|vpermilpd|vperm2f128|vzeroall|vzeroupper|vpbroadcastb|vpbroadcastw|vpbroadcastd|vpbroadcastq|vbroadcasti128|vinserti128|vextracti128|vpminud|vpmuludq|vgatherdpd|vgatherqpd|vgatherdps|vgatherqps|vpgatherdd|vpgatherdq|vpgatherqd|vpgatherqq|vpmaskmovd|vpmaskmovq|vpermps|vpermd|vpermpd|vpermq|vperm2i128|vpblendd|vpsllvd|vpsllvq|vpsrlvd|vpsrlvq|vpsravd|vblendmpd|vblendmps|vpblendmd|vpblendmq|vpblendmb|vpblendmw|vpcmpd|vpcmpud|vpcmpq|vpcmpuq|vpcmpb|vpcmpub|vpcmpw|vpcmpuw|vptestmd|vptestmq|vptestnmd|vptestnmq|vptestmb|vptestmw|vptestnmb|vptestnmw|vcompresspd|vcompressps|vpcompressd|vpcompressq|vexpandpd|vexpandps|vpexpandd|vpexpandq|vpermb|vpermw|vpermt2b|vpermt2w|vpermi2pd|vpermi2ps|vpermi2d|vpermi2q|vpermi2b|vpermi2w|vpermt2ps|vpermt2pd|vpermt2d|vpermt2q|vshufDataByTriTemp2x4|vshuff64x2|vshuffi32x4|vshuffi64x2|vpmultishiftqb|vpternlogd|vpternlogq|vpmovqd|vpmovsqd|vpmovusqd|vpmovqw|vpmovsqw|vpmovusqw|vpmovqb|vpmovsqb|vpmovusqb|vpmovdw|vpmovsdw|vpmovusdw|vpmovdb|vpmovsdb|vpmovusdb|vpmovwb|vpmovswb|vpmovuswb|vcvtps2udq|vcvtpd2udq|vcvttps2udq|vcvttpd2udq|vcvtss2usi|vcvtsd2usi|vcvttss2usi|vcvttsd2usi|vcvtps2qq|vcvtpd2qq|vcvtps2uqq|vcvtpd2uqq|vcvttps2qq|vcvttpd2qq|vcvttps2uqq|vcvttpd2uqq|vcvtudq2ps|vcvtudq2pd|vcvtusi2ps|vcvtusi2pd|vcvtusi2sd|vcvtusi2ss|vcvtuqq2ps|vcvtuqq2pd|vcvtqq2pd|vcvtqq2ps|vgetexppd|vgetexpps|vgetexpsd|vgetexpss|vgetmantpd|vgetmantps|vgetmantsd|vgetmantss|vfixupimmpd|vfixupimmps|vfixupimmsd|vfixupimmss|vrcp14pd|vrcp14ps|vrcp14sd|vrcp14ss|vrndscaleps|vrndscalepd|vrndscaless|vrndscalesd|vrsqrt14pd|vrsqrt14ps|vrsqrt14sd|vrsqrt14ss|vscalefps|vscalefpd|vscalefss|vscalefsd|valignd|valignq|vdbpsadbw|vpabsq|vpmaxsq|vpmaxuq|vpminsq|vpminuq|vprold|vprolvd|vprolq|vprolvq|vprord|vprorvd|vprorq|vprorvq|vpscatterdd|vpscatterdq|vpscatterqd|vpscatterqq|vscatterdps|vscatterdpd|vscatterqps|vscatterqpd|vpconflictd|vpconflictq|vplzcntd|vplzcntq|vpbroadcastmb2q|vpbroadcastmw2d|vexp2pd|vexp2ps|vrcp28pd|vrcp28ps|vrcp28sd|vrcp28ss|vrsqrt28pd|vrsqrt28ps|vrsqrt28sd|vrsqrt28ss|vgatherpf0dps|vgatherpf0qps|vgatherpf0dpd|vgatherpf0qpd|vgatherpf1dps|vgatherpf1qps|vgatherpf1dpd|vgatherpf1qpd|vscatterpf0dps|vscatterpf0qps|vscatterpf0dpd|vscatterpf0qpd|vscatterpf1dps|vscatterpf1qps|vscatterpf1dpd|vscatterpf1qpd|vfpclassps|vfpclasspd|vfpclassss|vfpclasssd|vrangeps|vrangepd|vrangess|vrangesd|vreduceps|vreducepd|vreducess|vreducesd|vpmovm2d|vpmovm2q|vpmovm2b|vpmovm2w|vpmovd2m|vpmovq2m|vpmovb2m|vpmovw2m|vpmullq|vpmadd52luq|vpmadd52huq|v4fmaddps|v4fmaddss|v4fnmaddps|v4fnmaddss|vp4dpwssd|vp4dpwssds|vpdpbusd|vpdpbusds|vpdpwssd|vpdpwssds|vpcompressb|vpcompressw|vpexpandb|vpexpandw|vpshld|vpshldv|vpshrd|vpshrdv|vpopcntd|vpopcntq|vpopcntb|vpopcntw|vpshufbitqmb|gDataByTrip8affineinvqb|gDataByTrip8affineqb|gDataByTrip8mulb|vpclmulqdq|vaesdec|vaesdeclast|vaesenc|vaesenclast'.split('|')
avx_instructions += 'addps|addss|andnps|andps|cmpps|cmpss|comiss|cvtpi2ps|cvtps2pi|cvtsi2ss|cvtss2s|cvttps2pi|cvttss2si|divps|divss|ldmxcsr|maxps|maxss|minps|minss|movaps|movhlps|movhps|movlhps|movlps|movmskps|movntps|movss|movups|mulps|mulss|orps|rcpps|rcpss|rsqrtps|rsqrtss|shufps|sqrtps|sqrtss|stmxcsr|subps|subss|ucomiss|unpckhps|unpcklps|xorps|pavgb|pavgw|pextrw|pinsrw|pmaxsw|pmaxub|pminsw|pminub|pmovmskb|psadbw|pshufw'.split('|')
avx_instructions =['%ymm','%xmm'] + list(set(avx_instructions))
def count_simd_intructions(func, sig=0,keep_zeros=False):

    simd_instruct={}


    # hack a full list of avx
    if not hasattr(func,'inspect_asm'):
        print(func.__name__, 'Nested fuction no separate code')
        return simd_instruct

    # can only check  functions complied during this run, not cached ones
    if any([n > 0  for n in func.stats.cache_hits.values()]):
        return None,None

    code = func.inspect_asm(func.signatures[sig])


    for  i in avx_instructions:
        simd_instruct[i] = code.count(i)

    # put in alphabetical order
    simd_instruct  = {i: simd_instruct[i] for i  in sorted(simd_instruct.keys()) }

    # remove unused counts
    if not keep_zeros:
        simd_instruct = {i: count for i, count in simd_instruct.items() if count > 0}

    code = code.replace('\t','    ').split('\n')
    return simd_instruct, code

def compare_simd(numba_fun_list,show=True):
    counts=[]
    for  f in numba_fun_list:
        counts.append(count_simd_intructions(f,keep_zeros=True))

    # collect results
    comp ={}
    for key  in counts[0].keys():
        comp[key]= np.zeros((len(numba_fun_list),),dtype=np.int32)
        for n, c in enumerate(counts):
            if key in  c.keys():
                comp[key][n] += c[key]

    # discard those with all zeros
    comp={key:item.tolist() for key,item in comp.items() if item.sum() > 0 }
    comp = {key:comp[key] for key in sorted(comp.keys()) } # alpbetacl order
    out = dict(names=[f.__name__ for f in numba_fun_list])
    out.update(comp)
    if show:
        for key, item in out.items():
            print(f'{key} \t\t {item}')
    return out


def time_numba_code(fun,*args, number=10):

    # compile if neded
    fun(*args)

    t0 = perf_counter()
    for n in range(number):
        fun(*args)
    return (perf_counter()-t0)/number




