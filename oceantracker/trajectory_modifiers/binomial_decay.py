import numpy as np

from oceantracker.trajectory_modifiers._base_trajectory_modifers import _BaseTrajectoryModifier
from oceantracker.util.parameter_checking import ParamValueChecker as PVC
from oceantracker.util.numba_util import njitOTparallel, prange
from oceantracker.util.random_util import binomial
from oceantracker.shared_info import shared_info as si


class BinomialDecay(_BaseTrajectoryModifier):
    '''
    Decays an integer count carried by each particle, eg. the number of DNA copies or of
    individuals a particle represents, and kills the particle when its count reaches zero.

    Each unit of the count survives a time step independently with probability
    ``p = exp(-decay_rate * |time_step|)``, so the new count is drawn from Binomial(count, p).
    This is binomial thinning which matches
    exponential decay at rate ``decay_rate`` exactly at the time steps,
    for any time step size. ``CullRate`` is the special case of a count of one.

    Decay is applied at every time step, including the time step of release, before statistics
    are counted, in the same way as ``CullRate``. Particles with a negative status,
    eg. outside the open boundary, are not decayed.

    The decay runs in parallel threads. As for dispersion, setting ``use_random_seed`` makes results
    reproducible only with ``processors=1``, as numba's random number generator is per thread
    and only the main thread is seeded.
    '''

    def __init__(self):
        super().__init__()

        self.add_default_params(
            initial_count=PVC(None, int, min=1, is_required=True,
                              doc_str='Count carried by each particle at release, eg. DNA copies per particle'),
            count_property_name=PVC('decaying_count', str,
                                    doc_str='Name of the particle property holding the count, as used in output files and statistics'),
            decay_rate=PVC(None, float, min=0.,
                           doc_str='Decay rate of each unit of the count, give this or "decay_time_scale"',
                           units='per sec'),
            decay_time_scale=PVC(None, float, min=1.0e-12,
                                 doc_str='e-folding time scale of the count, = 1/decay_rate, give this or "decay_rate"',
                                 units='sec'),
        )

    def add_required_classes_and_settings(self, **kwargs):
        params = self.params
        si.add_class('particle_properties', class_name='ManuallyUpdatedParticleProperty',
                     name=params['count_property_name'], initial_value=params['initial_count'],
                     dtype='float64', units='count',  # float64 as on the fly statistics only sum float64 properties
                     description=f'count decayed by trajectory modifier "{params["name"]}"')

    def initial_setup(self):
        super().initial_setup()
        params = self.params

        if (params['decay_rate'] is None) == (params['decay_time_scale'] is None):
            si.msg_logger.msg(f'BinomialDecay "{params["name"]}": give exactly one of "decay_rate" or "decay_time_scale"',
                              hint=f'got decay_rate={params["decay_rate"]}, decay_time_scale={params["decay_time_scale"]}',
                              fatal_error=True, caller=self)

        rate = params['decay_rate'] if params['decay_rate'] is not None else 1. / params['decay_time_scale']
        self.info['decay_rate'] = rate

        # abs() as survival probability depends on elapsed time, so is also valid for backtracking
        self.info['prob_survival'] = float(np.exp(-rate * abs(si.settings.time_step)))

    def check_requirements(self):
        self.check_class_required_fields_prop_etc(required_props_list=[self.params['count_property_name'], 'status'])

    def update(self, n_time_step, time_sec, active):
        part_prop = si.class_roles.particle_properties
        self._decay_and_kill(part_prop[self.params['count_property_name']].data, part_prop['status'].data,
                             self.info['prob_survival'], si.particle_status_flags.dead, active)

    @staticmethod
    @njitOTparallel
    def _decay_and_kill(count, status, prob_survival, status_dead, active):
        for nn in prange(active.size):
            n = active[nn]
            if status[n] < 0: continue  # dead, or outside domain or open boundary

            # count held as float64, which is exact for whole numbers up to 2**53
            remaining = binomial(np.int64(count[n]), prob_survival) if count[n] >= 1. else 0
            count[n] = remaining
            if remaining == 0:
                status[n] = status_dead
