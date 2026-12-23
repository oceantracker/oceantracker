"""Tests of the BinomialDecay trajectory modifier against analytic results.

Each unit of a particle's count survives a time step with probability p = exp(-dt/tau),
independently. Thinning composes, so a count C after k decay steps is Binomial(C, p**k),
and the total of N particles is Binomial(N*C, p**k).

Decay is applied in the time step of release, before statistics, so a particle released
at step j has had k - j + 1 decay steps when counted at step k.

Tolerances are 5 standard deviations of the analytic distribution. Runs are seeded, so
the tests are deterministic.
"""
import numba
import numpy as np
import pytest
from numba import njit
from scipy import stats as scipy_stats

from oceantracker.main import OceanTracker
from oceantracker.shared_info import shared_info as si
from oceantracker.trajectory_modifiers._base_trajectory_modifers import _BaseTrajectoryModifier
from oceantracker.trajectory_modifiers.binomial_decay import BinomialDecay
from oceantracker.trajectory_modifiers.cull_rate import CullRate
from oceantracker.util.random_util import binomial

MOVING = 10
DEAD = -5
N_SIGMA = 5.


@njit
def _seed_numba_random(seed):
    np.random.seed(seed)  # numba's generator is separate from numpy's


def _decay(count, status, p):
    BinomialDecay._decay_and_kill(count, status, p, DEAD, np.arange(count.size, dtype=np.int32))


def _assert_binomial_total(observed, n_trials, prob, label=''):
    mean = n_trials * prob
    sd = np.sqrt(n_trials * prob * (1. - prob))
    assert abs(observed - mean) <= N_SIGMA * sd + 1e-9, \
        f'{label} total {observed} differs from {mean:.1f} by more than {N_SIGMA} sd = {sd:.1f}'


# ---------------------------------------------------------------------------------------------
# kernel tests, no OceanTracker run
# ---------------------------------------------------------------------------------------------

@njit
def _binomial_draws(n, p, n_draws, seed):
    np.random.seed(seed)
    out = np.empty(n_draws, np.int64)
    for i in range(n_draws):
        out[i] = binomial(n, p)
    return out


@pytest.mark.parametrize('n, p', [
    (20, 0.1), (20, 0.9),  # inversion, n*min(p, 1-p) <= 30
    (1000, 0.02), (1000, 0.98),  # inversion, large n
    (75, 0.45), (100, 0.6),  # BTPE
    (400, 0.85), (5000, 0.3),  # BTPE, wide distributions
])
def test_binomial_sampler_distribution(n, p):
    # each of the sampler's algorithms, and p above and below 0.5, against the binomial probabilities
    x = _binomial_draws(n, p, 200_000, 5)
    assert x.min() >= 0 and x.max() <= n
    observed = np.bincount(x, minlength=n + 1)
    expected = x.size * scipy_stats.binom.pmf(np.arange(n + 1), n, p)
    ok = expected >= 5  # usual chi-square validity, pool the sparse tails
    obs = np.append(observed[ok], observed[~ok].sum())
    exp = np.append(expected[ok], expected[~ok].sum())
    assert scipy_stats.chisquare(obs, exp * obs.sum() / exp.sum()).pvalue > 1e-4


@pytest.mark.parametrize('n, p', [
    (100_000, 0.5), (1_000_000, 0.5), (1_000_000, np.exp(-1. / 6.)),  # numba's np.random.binomial drew too few here
    (10 ** 12, 0.5), (2 ** 53, 1e-3), (10 ** 12, 1e-11),
])
def test_binomial_sampler_large_n_unbiased(n, p):
    x = _binomial_draws(n, p, 100_000, 6)
    var = n * p * (1. - p)
    assert abs(x.mean() - n * p) <= N_SIGMA * np.sqrt(var / x.size)
    assert abs(x.var() / var - 1.) < 0.03  # sd of sample variance is 0.45%


def test_binomial_sampler_edge_cases():
    for n in (0, 1, 10 ** 12):
        assert binomial(n, 0.) == 0
        assert binomial(n, 1.) == n
    assert binomial(0, 0.5) == 0
    assert set(_binomial_draws(1, 0.3, 10_000, 7)) == {0, 1}


def test_kernel_pulse_mean_and_binomial_distribution():
    _seed_numba_random(1)
    n_part, copies, p = 200_000, 20, np.exp(-0.1)
    count = np.full(n_part, float(copies))
    status = np.full(n_part, MOVING, np.int8)

    for k in range(1, 6):
        _decay(count, status, p)
        _assert_binomial_total(count.sum(), n_part * copies, p ** k, label=f'step {k}')

    # per particle counts after 5 steps are Binomial(copies, p**5)
    q = p ** 5
    assert abs(count.var() / (copies * q * (1. - q)) - 1.) < 0.02
    observed = np.bincount(count.astype(np.int64), minlength=copies + 1)
    expected = n_part * scipy_stats.binom.pmf(np.arange(copies + 1), copies, q)
    ok = expected >= 5  # usual chi-square validity, pool the sparse tail
    obs = np.append(observed[ok], observed[~ok].sum())
    exp = np.append(expected[ok], expected[~ok].sum())
    assert scipy_stats.chisquare(obs, exp * obs.sum() / exp.sum()).pvalue > 1e-4

    # counts stay whole numbers, and a particle is dead exactly when its count is zero
    assert np.all(count == np.round(count))
    np.testing.assert_array_equal(status == DEAD, count == 0)


def test_kernel_large_counts():
    # n*p > 30 uses the BTPE algorithm, check it and that float64 counts stay exact
    # numba's own np.random.binomial took ~2000 s per draw for a count of 1e12, and drew from fewer trials than the count
    _seed_numba_random(2)
    n_part, copies, p = 1_000, 1e10, 0.5
    count = np.full(n_part, copies)
    status = np.full(n_part, MOVING, np.int8)
    _decay(count, status, p)
    assert np.all(count == np.round(count))
    _assert_binomial_total(count.sum(), n_part * copies, p)
    assert abs(count.var() / (copies * p * (1. - p)) - 1.) < 0.1  # sd of sample variance is 1.4%


def test_kernel_count_one_matches_cull_rate():
    # with a count of one, BinomialDecay is CullRate: both kill each particle with probability 1 - p
    _seed_numba_random(3)
    n_part, p, n_steps = 100_000, np.exp(-0.2), 10
    active = np.arange(n_part, dtype=np.int32)

    count = np.ones(n_part)
    status_binomial = np.full(n_part, MOVING, np.int8)
    status_cull = np.full(n_part, MOVING, np.int8)
    for k in range(1, n_steps + 1):
        _decay(count, status_binomial, p)
        CullRate._do_cull(status_cull, 1. - p, DEAD, active)
        alive_binomial = np.count_nonzero(status_binomial >= 0)
        alive_cull = np.count_nonzero(status_cull >= 0)
        _assert_binomial_total(alive_binomial, n_part, p ** k, label=f'BinomialDecay step {k}')
        _assert_binomial_total(alive_cull, n_part, p ** k, label=f'CullRate step {k}')
        sd_diff = np.sqrt(2 * n_part * p ** k * (1 - p ** k))
        assert abs(alive_binomial - alive_cull) <= N_SIGMA * sd_diff

    np.testing.assert_array_equal(count[status_binomial >= 0], 1.)


def test_kernel_skips_negative_status_and_kills_zero_counts():
    _seed_numba_random(4)
    flags = si.particle_status_flags
    status = np.array([flags.notReleased, flags.dead, flags.outside_domain, flags.outside_open_boundary,
                       flags.stationary, flags.stranded_by_tide, flags.on_bottom, flags.moving, flags.moving],
                      np.int8)
    count = np.array([50., 50., 50., 50., 1e6, 1e6, 1e6, 1e6, 0.])
    _decay(count, status, 0.5)

    # negative statuses are untouched
    np.testing.assert_array_equal(count[:4], 50.)
    np.testing.assert_array_equal(status[:4], [flags.notReleased, flags.dead, flags.outside_domain, flags.outside_open_boundary])
    # all non-negative statuses are decayed, and keep their status while count > 0
    assert np.all(count[4:8] < 1e6) and np.all(count[4:8] > 0)
    np.testing.assert_array_equal(status[4:8], [flags.stationary, flags.stranded_by_tide, flags.on_bottom, flags.moving])
    # zero count is killed
    assert count[8] == 0 and status[8] == flags.dead


def test_kernel_no_decay_when_rate_zero():
    count = np.full(100, 7.)
    status = np.full(100, MOVING, np.int8)
    _decay(count, status, 1.)
    np.testing.assert_array_equal(count, 7.)
    assert np.all(status == MOVING)


# ---------------------------------------------------------------------------------------------
# OceanTracker runs
# ---------------------------------------------------------------------------------------------

class RecordCounts(_BaseTrajectoryModifier):
    # records, at every time step, totals over particles with status >= 0 and the counts of particles
    # released in that time step. Seen before or after decay, depending on its order in trajectory_modifiers
    records = []

    def update(self, n_time_step, time_sec, active):
        part_prop = si.class_roles.particle_properties
        status = part_prop['status'].get_values(active)
        alive = active[status >= 0]
        count = part_prop['decaying_count'].get_values(alive) if 'decaying_count' in part_prop else np.ones(alive.size)
        new = alive[part_prop['time_released'].get_values(alive) == time_sec]
        RecordCounts.records.append(dict(
            time_sec=time_sec,
            num_alive=alive.size,
            total_count=float(count.sum()),
            num_left_domain=int(np.count_nonzero((status < 0) & (status > si.particle_status_flags.dead))),
            new_IDs=new.copy(),
            new_counts=part_prop['decaying_count'].get_values(new).copy() if 'decaying_count' in part_prop else None,
            max_buffer_index=int(active.max()) if active.size > 0 else -1,
        ))


RECORDER = 'tests.unit_tests.test_binomial_decay.RecordCounts'


@pytest.fixture
def decay_run(base_settings, reader_demo_schism3D, schism3D_release_locations):
    def make(time_step=600, pulse_size=1000, release_interval=0., duration=12 * 3600, **settings):
        RecordCounts.records = []
        ot = OceanTracker()
        ot.settings(**base_settings)
        ot.settings(time_step=time_step, max_run_duration=duration, use_random_seed=True, **settings)
        ot.add_class('reader', **reader_demo_schism3D)
        ot.add_class('release_groups', name='rg', class_name='PointRelease',
                     points=[schism3D_release_locations['deep_point']],
                     release_interval=release_interval, pulse_size=pulse_size)
        return ot
    return make


@pytest.mark.validation
def test_pulse_total_decays_exponentially(decay_run):
    """Single pulse of N particles with C copies: total at step k is Binomial(N*C, p**(k+1))."""
    n_part, copies, tau, dt = 1000, 100, 3 * 3600., 600.
    ot = decay_run(time_step=dt, pulse_size=n_part)
    ot.add_class('trajectory_modifiers', name='decay', class_name='BinomialDecay',
                 initial_count=copies, decay_time_scale=tau)
    ot.add_class('trajectory_modifiers', name='record', class_name=RECORDER)
    ot.add_class('particle_statistics', name='totals', class_name='GriddedStats2D_timeBased',
                 rows=10, cols=10, span_x=200_000, span_y=200_000, release_group_centered_grids=True,
                 update_interval=dt, status_list=['moving', 'on_bottom', 'stranded_by_tide', 'stationary'],
                 particle_property_list=['decaying_count'])
    case_info_file = ot.run()
    assert case_info_file is not None

    rec = RecordCounts.records
    assert len(rec) > 60
    assert all(r['num_left_domain'] == 0 for r in rec), 'particles left the domain, totals not comparable'
    p = np.exp(-dt / tau)
    for k, r in enumerate(rec):
        _assert_binomial_total(r['total_count'], n_part * copies, p ** (k + 1), label=f'step {k}')

    # same totals summed by on the fly statistics, which are what users read
    from oceantracker.read_output.python import load_output_files
    s = load_output_files.load_stats_data(case_info_file, name='totals')
    stats_total = s['sum_decaying_count'].sum(axis=tuple(range(1, s['sum_decaying_count'].ndim)))
    recorded = {r['time_sec']: r['total_count'] for r in rec}
    for t, total in zip(s['time'], stats_total):
        assert total == recorded[t]


@pytest.mark.validation
def test_continuous_release_plateau(decay_run):
    """Release of P particles with C copies every time step, ie. a source S = P*C/dt copies per second.

    The total is a sum of independent Binomial(P*C, p**j), j = 1, 2, ..., so at the plateau
        mean     = P*C * p/(1-p)
        variance = P*C * (p/(1-p) - p**2/(1-p**2))
    The mean equals the continuous-time plateau S/gamma = S*tau, less S*dt/2 + O(dt**2/tau).
    """
    pulse, copies, tau, dt = 20, 50, 2 * 3600., 600.
    ot = decay_run(time_step=dt, pulse_size=pulse, release_interval=dt, duration=22 * 3600)
    ot.add_class('trajectory_modifiers', name='decay', class_name='BinomialDecay',
                 initial_count=copies, decay_rate=1. / tau)
    ot.add_class('trajectory_modifiers', name='record', class_name=RECORDER)
    assert ot.run() is not None

    rec = RecordCounts.records
    assert all(r['num_left_domain'] == 0 for r in rec), 'particles left the domain, totals not comparable'
    p = np.exp(-dt / tau)
    pc = pulse * copies
    mean = pc * p / (1 - p)
    sd = np.sqrt(pc * (p / (1 - p) - p ** 2 / (1 - p ** 2)))

    # after 8 tau the total is within 5 sd of the plateau, to within p**(k+1) of it
    t0 = rec[0]['time_sec']
    plateau = np.array([r['total_count'] for r in rec if r['time_sec'] - t0 >= 8 * tau])
    assert plateau.size > 10
    assert np.all(np.abs(plateau - mean) <= N_SIGMA * sd), f'plateau {plateau} expected {mean:.0f} +- {sd:.0f}'
    assert abs(plateau.mean() - mean) <= 3 * sd

    # discrete plateau against continuous-time S/gamma
    source = pc / dt
    assert abs(mean - (source * tau - source * dt / 2)) < source * dt ** 2 / tau
    assert abs(plateau.mean() - source * tau) <= source * dt / 2 + 3 * sd


@pytest.mark.validation
def test_count_one_matches_cull_rate(decay_run):
    """With one copy per particle the number of live particles follows CullRate."""
    n_part, tau, dt = 2000, 3 * 3600., 600.
    alive = {}
    for name, decay in [('binomial', dict(class_name='BinomialDecay', initial_count=1, decay_time_scale=tau)),
                        ('cull_rate', dict(class_name='CullRate', decay_rate=1. / tau))]:
        ot = decay_run(time_step=dt, pulse_size=n_part)
        ot.add_class('trajectory_modifiers', name='decay', **decay)
        ot.add_class('trajectory_modifiers', name='record', class_name=RECORDER)
        assert ot.run() is not None
        alive[name] = np.array([r['num_alive'] for r in RecordCounts.records])
        assert all(r['num_left_domain'] == 0 for r in RecordCounts.records)

    p = np.exp(-dt / tau)
    q = p ** (np.arange(alive['binomial'].size) + 1)
    sd = np.sqrt(n_part * q * (1 - q))
    for name, a in alive.items():
        assert np.all(np.abs(a - n_part * q) <= N_SIGMA * sd + 1e-9), name
    assert np.all(np.abs(alive['binomial'] - alive['cull_rate']) <= N_SIGMA * np.sqrt(2) * sd + 1e-9)


def test_run_reproducible_with_use_random_seed(decay_run):
    """The decay draws from numba's generator, which setting use_random_seed seeds,
    on the main thread only, so reproducible with processors=1."""
    totals = []
    for _ in range(2):
        ot = decay_run(time_step=600, pulse_size=200, duration=6 * 3600, processors=1)
        ot.add_class('trajectory_modifiers', name='decay', class_name='BinomialDecay',
                     initial_count=100, decay_time_scale=3600.)
        ot.add_class('trajectory_modifiers', name='record', class_name=RECORDER)
        assert ot.run() is not None
        totals.append([r['total_count'] for r in RecordCounts.records])
    assert totals[0] == totals[1]


def test_released_particles_start_with_full_count_in_reused_buffer_slots(decay_run):
    """Regression: particles released into buffer slots freed by removed dead particles must
    start with initial_count, not the zero count of the dead particle that held the slot."""
    copies = 10
    # recorder added before decay, so it sees counts at release, before the first decay
    ot = decay_run(time_step=600, pulse_size=5, release_interval=600, duration=12 * 3600,
                   particle_buffer_initial_size=20, min_dead_to_remove=1)
    ot.add_class('trajectory_modifiers', name='record', class_name=RECORDER)
    ot.add_class('trajectory_modifiers', name='decay', class_name='BinomialDecay',
                 initial_count=copies, decay_time_scale=1800.)
    assert ot.run() is not None

    rec = RecordCounts.records
    reused = False
    max_index = -1
    for r in rec:
        assert r['new_IDs'].size == 5
        np.testing.assert_array_equal(r['new_counts'], copies)
        reused |= bool(r['new_IDs'].min() <= max_index)
        max_index = max(max_index, r['max_buffer_index'])
    assert reused, 'no buffer slot was reused, test does not cover the bug'


@pytest.mark.parametrize('params', [
    dict(initial_count=1),  # neither rate nor time scale
    dict(initial_count=1, decay_rate=1e-4, decay_time_scale=1e4),  # both
    dict(decay_rate=1e-4),  # no initial count
    dict(initial_count=0, decay_rate=1e-4),
], ids=['no_rate', 'rate_and_time_scale', 'no_initial_count', 'zero_initial_count'])
def test_bad_params_are_errors(decay_run, params):
    ot = decay_run(duration=3600)
    ot.add_class('trajectory_modifiers', name='decay', class_name='BinomialDecay', **params)
    # OceanTracker traps setup errors and reports them, returning no case info file
    assert ot.run() is None
