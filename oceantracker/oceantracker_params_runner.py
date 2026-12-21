import psutil
import sys
from copy import deepcopy, copy
from os import path

import numpy as np
import traceback

# reimports to ensure a clean run
import importlib

# import shared info, but force a fresh import to avoid contamination between runs of shared variable
# must be done before other ot imports
import oceantracker.shared_info
importlib.reload(oceantracker.shared_info)


# now import si from shared info for use here and same for any subsequent modules using si
from oceantracker.shared_info import shared_info as si


from time import  perf_counter
from oceantracker.util.message_logger import OTinput_error, OTfatal_error, OTunexpected_error
from oceantracker.util import profiling_util, computer_info_util, timer_tree

from oceantracker.util import time_util, output_util, save_state_util, numba_util

from oceantracker.util import json_util, setup_util
from datetime import datetime

from oceantracker import definitions
import cProfile, pstats, io
import  sys

class OceanTrackerParamsRunner(object):
    # this class runs a single case
    def __init__(self):
        # set up info/attributes
        super().__init__()  # required
        self.si = si # alternative access to shared info

    def run(self, user_given_params):
        # entry point to start run
        self.start_date = datetime.now()
        self.start_time = perf_counter()
        profiler = None
        case_info_file = None

        # clear out classes from class instance of SharedInfo if running series
        # of runs in same py script
        si._setup_shared_info()
        ml = si.msg_logger
        err_hint = 'check for first error above or in log file.txt or .err file '

        try:
            with si.timer('Setup'):
                # unpack params into working version as si.working_params
                # and set up output directory and log file
                self._setup_working_params_and_output_folder_etc(user_given_params)

                ml.msg(f'Starting user param. runner at { time_util.iso8601_str(datetime.now())}', tabs=2)
                ml.hori_line()

            # numba's environment is now set up, so can import it to time its compiles
            si.timer.start_numba_compile_timing()

            if si.settings.cProfile:
                ml.msg('Activated cProfiler', hint='Profiling may slow code', warning=True)
                profiler = cProfile.Profile()
                profiler.enable()

            # _________ do run ____________________________
            case_info_file= self._run_case()

        except OTinput_error as e:
            ml.msg(f'Parameters/setup has errors', hint= 'see above')
            si.msg_logger.write_error_log_file(e, si)

        except OTfatal_error as e:
            ml.msg(f'Single parameter/setup error requiring immediate exit', hint=err_hint, error=True)
            si.msg_logger.write_error_log_file(e, si)

        except FileNotFoundError as e:
            ml.msg(f'Could not find hindcast file? or other required file',  hint=err_hint, error=True)
            si.msg_logger.write_error_log_file(e, si)

        except OSError as e:
            # path may already exist, but if not through other error, exit
            si.msg_logger.msg(f'Failed to make run output dir or invalid file name', hint=err_hint, error=True)
            si.msg_logger.write_error_log_file(e,si)

        except Exception as e:
            si.msg_logger.write_error_log_file(e, si)
            ml.msg(f' Unexpected error  ', error=True, hint=err_hint)

        si.timer.stop_numba_compile_timing()

        # ----- wrap up ---------------------------------
        ml.set_screen_tag('end')
        ml.hori_line()

        # write a summary of errors etc
        ml.msg(f'Finished "{si.run_info.tag}"')
        ml.msg('\t started: ' + str(self.start_date) + ', ended: ' + str(datetime.now()), wrap=False)
        ml.msg('Computational time = ' + str(datetime.now() - self.start_date) , tabs=3)
        ml.msg(f'Max. memory used {si.run_info.max_memory_usedGB:4.2f} GB', tabs=3)

        # show any errors etc, at end as well
        ml.hori_line(f'Issues    (check above,  any errors repeated below)')
        el  = ml.msg_lists
        num_errors = len(el['fatal_error']) + len(el['error'])
        ml.msg(f'{num_errors:3d} errors,  {len(el["strong_warning"]):3d} strong warnings, {len(el["warning"]):3d} warnings, {len(el["note"]):3d} notes', tabs=1)
        for v in ml.msg_lists['strong_warning']:
            ml._print_msg('\t'+ v)
        if  num_errors > 0:
            ml.msg(f'>>>>>>> Found {num_errors:2d} errors <<<<<<<<<<<<',
                   hint='Look for first error above or below  or in  *_caseLog.txt and *_caseLog.err files, plus particle_prop_on_error.nc and and class_info_on_error.json')
            for v in ml.msg_lists['error']:
                ml._print_msg('\t'+ v)
            for v in ml.msg_lists['fatal_error']:
                ml._print_msg('\t'+ v)
            ml.hori_line()

        if case_info_file is  None:
            ml.msg(f'>>>> Fatal errors, run did not complete',
                   hint='check for first error above, log file.txt or .err file ')
        else:
            # success!
            if si.run_info.restarting:
                # successful run so clear saved state dir
                if path.isdir(si.output_files['saved_state_dir']):
                    ml.msg(f'Run complete: removing saved state folder {si.output_files["saved_state_dir"]}')
                    import shutil
                    shutil.rmtree(si.output_files['saved_state_dir'])

            ml.msg(f'Output in "{si.run_info.run_output_dir}"')
        ml.hori_line()
        ml.msg('')

        self._write_params_as_executed(si.output_files)

        # write profiler file
        if si.settings.cProfile and profiler is not None:
            self._write_cprofile_results(profiler)

        ml.close()

        return case_info_file

    def _setup_working_params_and_output_folder_etc(self, user_given_params):
        #  message logger setup, build working params, output dir

        ml = si.msg_logger
        ml.reset()
        ml.set_screen_tag('helper')
        setup_util.check_python_version(ml)

        ml.hori_line()
        ml.msg(f'{definitions.package_fancy_name} {definitions.version_str()}  starting setup helper "main.py":')

        # split params in to settings, core and class role params
        si.working_params = setup_util._build_working_params(deepcopy(user_given_params), si)

        # overwrite si.setting default values with working params
        for key in  si.settings.possible_values():
            if key in  si.working_params['settings']:
                setattr(si.settings, key, si.working_params['settings'][key])
            else:
                # obsolete keys are not in working params None
                setattr(si.settings, key, None)
        ml.msg(f'Started')

        ri = si.run_info

        # setup output dir and msg files
        si.output_files,ri.restarting = setup_util.setup_output_dir(si)
        ri.run_output_dir = si.output_files['run_output_dir']
        ri.tag = path.basename(ri.run_output_dir)

        # setup any restart or continuation
        si.saved_state_info = setup_util.setup_restart_continuation(si)

        # set up message loggers log file
        si.output_files['run_log'], si.output_files['run_error_file'] = ml.set_up_files(si)  # message logger output file setup
        si.msg_logger.settings(max_warnings=si.settings.max_warnings)
        ml.msg(f'Output is in dir "{si.output_files["run_output_dir"]}"',
               hint='see for copies of screen output and user supplied parameters, plus all other output')

        # move stuff to run info as central repository
        ri.model_direction = -1 if si.settings.backtracking else 1  # move key  settings to run Info

        # write raw params to a file
        if not si.run_info.restarting:
            setup_util.write_params_raw_user(si.output_files, user_given_params, si)

        # setup numba before first import as its environment variable settings  have to be set before first import on Numba
        # set numba config environment variables, before any import of numba, eg by readers,
        numba_util.config_numba_environment_and_random_seed(si.settings, ml, caller=self)

        # import all package parameter classes and build short name package tree to shared info
        # must be after numba setup as it imports al classes
        si.class_importer._build_class_tree_ans_short_name_map()

        # class free would apply njitOT  and njitOTparrallel to functions and static methods,
        # which need there cache and parallel arguments tweaked to user given settings before complilation
        numba_util.tweak_njit_decorator_kwargs_to_user_settings(si.settings)

        ml.set_screen_tag('setup')
        ml.hori_line()
        ml.msg(f' {definitions.package_fancy_name} {definitions.version_str()} ')

    def _run_case(self):
        ml = si.msg_logger # shortcut for logger

        # add any user given dir to python path
        for p in si.settings.add_path:
            if path.isdir(p):
                sys.path.append(path.abspath(p))
            else:
                si.msg_logger.msg(f'setting "add_path: : Cannot find path "{p}" to add to python package path',
                                  error=True)


# - -------- start set up---------------------------------------------------------------------
        with si.timer('Building classes'):
            # must make fields first, so other claseses can add own required fields
            self._build_field_group_manager(si.working_params)

            self._make_all_class_instances_from_params(si.working_params)
            ##raise Exception('debug -error handing check')

            # add release groups and find start and end times based on release groups
            self._add_release_groups_to_get_run_start_end(si.working_params)

            self._initial_setup_all_classes(si.working_params)

            self._final_setup_all_classes()

            self._do_run_integrity_checks()

        # check memory usage
        mem_used = psutil.Process().memory_info().vms
        si.run_info['max_memory_usedGB'] = mem_used / 10 ** 9

        if mem_used > int(0.9 * psutil.virtual_memory().total):
            ml.msg(f'Oceantracker is using more than 90% of memory= {mem_used/10**9} Giga bytes, so may run slow or fail ', warning=True,
                   hint=f'First try reduce setting "time_buffer_size" currently = {si.settings.time_buffer_size}, then try reducing number of particles ')

        # -----------run-------------------------------
        si.msg_logger.hori_line()
        si.msg_logger.progress_marker(f'Starting "{path.basename(si.run_info.run_output_dir)}",  duration: {time_util.seconds_to_pretty_duration_string(si.run_info.duration)}')
        si.msg_logger.msg(f'From {time_util.seconds_to_isostr(si.run_info.start_time)} to  {time_util.seconds_to_isostr(si.run_info.end_time)}', tabs=3)
        si.msg_logger.msg(f'Time step {si.settings.time_step:5.1f} sec', tabs=3)
        si.msg_logger.msg(f'using: A_Z_profile = {si.settings.use_A_Z_profile}, bottom_stress = {si.settings.use_bottom_stress}', tabs=4)
        # solve
        with si.timer('Time stepping'):
            si.core_class_roles.solver.solve() # do time stepping

        # -----------done -------------------------------
        with si.timer('Close down'):
            si.output_files['release_groups'] = output_util.write_release_group_netcdf(si)  # write release groups
            ml.hori_line('Closing all classes')
            with si.timer('Closing classes'):
                for i in si._all_class_instance_pointers_iterator(): i.close()  # close all instances, eg their files if not close etc

            # check for non-releases
            # flag if some release groups did not release
            for name, i in si.class_roles.release_groups.items():
                if i.info['number_released'] == 0:
                    ml.msg(f'No particles were released by release_group named= "{name}"',
                           strong_warning=True,
                           caller=i,
                           hint='Release point/polygon or grid may be outside domain and or in permanently dry cells?, mismatch of release coords and hindcast, betweem meters and GPS? )')

            with si.timer('Write case info file'):
                case_info_file = self._write_case_info_file(self.start_date, self.start_time)

        # ----- wrap up ---------------------------------
        ml.set_screen_tag('end')
        ml.hori_line()
        
        # write a summary of errors etc
        ml.msg(f'Finished "{si.run_info.tag}"')
        self._print_timings()

        return case_info_file

    @staticmethod
    def _timer_snapshot():
        # timer tree with all numba compile time, wherever it was triggered, moved into setup
        snapshot = si.timer.snapshot()
        return timer_tree.move_timer_under(snapshot, timer_tree.numba_compile_name, 'Setup')

    def _print_timings(self):
        # timer tree, with time not covered by a timer's displayed children as "Other"
        ml = si.msg_logger
        snapshot = self._timer_snapshot()
        total_time = max(snapshot['time'], 1e-9)
        # class instance timers are named by the instance's name, eg "water_velocity", show these in the same style as the others
        rows = [('    ' * depth + name[:1].upper() + name[1:].replace('_', ' '), t)
                for depth, name, t in si.timer.table_rows(snapshot, min_fraction=0.001)]

        # fixed widths so columns stay aligned for runs of up to a year (31,536,000.00 s, 13 chars)
        name_width = max(len(name) for name, _ in rows)
        ml.msg('Timings:', tabs=1)
        for name, t in rows:
            ml.msg(f'{name:<{name_width}}  {t:>13,.2f} s  {100 * t / total_time:5.1f}%', tabs=2)

    def _make_all_class_instances_from_params(self, working_params):

        fgm = si.core_class_roles['field_group_manager']
        ccr = working_params['core_class_roles']
        for role, params in ccr.items():
            if role in ['particle_group_manager', 'solver', 'tidal_stranding']:
                i= si.add_class(role,params=params)
            pass

        if si.settings.use_dispersion:
            i = si.add_class('dispersion', params= ccr['dispersion'])

        if fgm.info['is3D']:
            i = si.add_class('resuspension', params=ccr['resuspension'])

        if si.settings.write_tracks:
            si.add_class('tracks_writer', params= ccr['tracks_writer'], caller=self)

        # do class role lists
        for role, param_list in working_params['class_roles'].items():
            if role in ['nested_readers']: continue # nested readers handled by field group manager
            for params in param_list:
                i = si.add_class(role, params=params)

        if ccr['integrated_model'] is not None:
            si.add_class('integrated_model', ccr['integrated_model'])
        pass

    def _do_run_integrity_checks(self):
        #todo add hindcast checks
        #si.core_class_roles.field_group_manager.hindcast_integrity()

        # check all have required, fields, part props and grid data
        for i in si._all_class_instance_pointers_iterator():
            i.check_requirements()

    def _initial_setup_all_classes(self,working_params):
        # initialise all classes, order is important!

        t0 = perf_counter()
        settings = si.settings
        ri = si.run_info
        fgm = si.core_class_roles.field_group_manager

        fgm.add_part_prop_from_fields_plus_book_keeping()  # todo move back to make instances
        si.msg_logger.progress_marker('Starting initial setup of all classes')

        # schedule all release groups, now run start and end are known
        ri.cumulative_number_released = np.zeros((si.run_info.times.size, ), dtype= np.int64)
        ri.forecasted_number_alive = ri.cumulative_number_released.copy()
        max_ages = []
        for name, i in si.class_roles.release_groups.items():
            p = i.params
            i.initial_setup() # delayed set up

            # note if there is no end point to releases
            i.info['no_end_to_release'] = p['duration'] is None and p['end'] is None and p['release_interval'] > 0.

            i.add_scheduler('release',start=p['start'], end=p['end'], duration=p['duration'],
                            interval =p['release_interval'], caller=i)
            # max_ages needed for culling operations
            i.params['max_age'] = si.info.large_float if i.params['max_age'] is None else i.params['max_age']
            i.params['max_age'] = np.round((i.params['max_age'] / si.settings.time_step)) * si.settings.time_step # round max age to time steps
            max_ages.append(i.params['max_age'])

            # find total released to date at each time step
            cumulative_number_released = np.cumsum(i.schedulers['release'].task_flag *i.info['number_per_release'])
            ri.cumulative_number_released += cumulative_number_released

            # after max age at nt1,  number alive is constant
            nt1 = min(int(i.params['max_age']/si.settings.time_step),  si.run_info.times.size-1)
            forecasted_number_alive = cumulative_number_released.copy()
            forecasted_number_alive[nt1:] = cumulative_number_released[nt1]

            #none alive after time step nt2
            nt2 = min(nt1 + int(i.params['max_age'] / si.settings.time_step) +1, si.run_info.times.size)
            forecasted_number_alive[nt2:] = 0
            ri.forecasted_number_alive += forecasted_number_alive

        # use forecast number alive to set up particle chunking, for memory buffers and output files
        ri.forecasted_max_number_alive = int(ri.forecasted_number_alive.max())

        # particle buffer, choose smaller of forecasted or given buffer sise
        settings.particle_buffer_initial_size = min(ri.forecasted_max_number_alive, settings.particle_buffer_initial_size)

        # particle group manager for particle handing infra-structure
        pgm = si.core_class_roles.particle_group_manager
        pgm.initial_setup()

        # record max age for each group, used to kill old particles
        pgm.info['max_age_for_each_release_group'] = np.asarray(max_ages)

        # make other core classes
        ccr = si.core_class_roles
        ccr.solver.initial_setup()

        if si.settings.use_dispersion:
            ccr.dispersion.initial_setup()

        if si.run_info.is3D_run and si.settings.use_resuspension:
            ccr.resuspension.initial_setup()

        # initialise other user classes, which may depend on custom particle props above or reader field, not sure if order matters
        for role in ['particle_properties','time_varying_info','velocity_modifiers', 'trajectory_modifiers', 'particle_statistics', 'event_loggers']:
            for name, i in si.class_roles[role].items():
                i.initial_setup()

        if si.settings.write_tracks:
            si.core_class_roles.tracks_writer.initial_setup()

        # do integrated models last, which may add release groups
        if si.core_class_roles.integrated_model is not None:
            si.core_class_roles.integrated_model.initial_setup()


        si.msg_logger.progress_marker('Done initial setup of all classes', start_time=t0,tabs=1)

    def _final_setup_all_classes(self):
        # finalise alll classes setup  after all initialised

        for role, i in si.core_class_roles.items():
            if i is not None and role not in ['field_group_manager']:
                i.final_setup()

        for role, item in si.class_roles.items():
            for name, i in item.items():
                if i is not None:
                    i.final_setup()  # some require instanceID from above add class to initialise

        pass

    def _add_release_groups_to_get_run_start_end(self, working_params):
        # particle_release groups setup and instances,
        # find extremes of  particle existence to calculate model start time and duration
        # also set particle chunking based on estimated max. number alive during the run
        t0 = perf_counter()
        ri = si.run_info
        md = ri.model_direction
        fgm= si.core_class_roles.field_group_manager

        hi_start, hi_end = fgm.info['start_time'],fgm.info['end_time']

        if si.run_info.continuing or si.run_info.restarting:
            # if restarting use original start time as hindcast  start time
            hi_start = si.saved_state_info['first_run_start_time']

        if len(si.class_roles['release_groups']) == 0:
            si.msg_logger.msg('No particle "release_groups" parameters found', error=True, caller=self)

        # set up to start end times based on release_groups
        # set up release groups and find first release time to start model
        first_time = []
        last_time = []
        default_start = hi_end   if si.settings.backtracking else hi_start
        default_end   = hi_start if si.settings.backtracking else hi_end

        # get start and end  times from release groups
        for name, rg in si.class_roles['release_groups'].items():
            rg_params = rg.params
            rg.initial_setup()
            start =  default_start if rg_params['start'] is None else  rg_params['start']

            if rg_params['end'] is None and rg_params['duration'] is None:
                duration = np.abs( default_end-start)
            elif rg_params['end'] is not None:
                # param end take precedence over duration param
                duration =  np.abs( rg_params['end']-start)
            else:
                duration =  rg_params['duration']

            life_span = duration if rg_params['max_age'] is None else duration + rg_params['max_age']
            first_time.append(start)
            last_time.append( start + md * life_span)

        # set model run start/end time allowing for back tracking
        start_time = float(np.min(md * np.asarray(first_time)) * md)

        # force use of restarting time
        if si.run_info.continuing or si.run_info.restarting:
            start_time = si.saved_state_info['restart_time']

        if  not (hi_start <= start_time <= hi_end):
            si.msg_logger.msg(f'Start time = "{time_util.seconds_to_isostr(start_time)}" is outside the hindcast times',fatal_error=True, caller=self,
                              hint =f'Hindcast is {time_util.seconds_to_isostr(hi_start)} to {time_util.seconds_to_isostr(hi_end)}')

        # clip end time to be within hindcast
        end_time   = float(np.max(md * np.asarray(last_time )) * md)
        end_time = max(end_time, hi_start) if si.settings.backtracking else min(end_time, hi_end)

        # get duration clipped by max duration
        duration =  abs(end_time-start_time)

        # overide run duration with user setting if given
        if si.settings.max_run_duration is not None:  duration = min(si.settings.max_run_duration,duration)

        # record info in run
        ri.start_time = start_time
        ri.times    = ri.start_time  + md * np.arange(0., duration + si.settings.time_step, si.settings.time_step)
        ri.end_time = ri.times[-1] # adjust end to last time step

        # useful information
        ri.duration = abs(ri.times[-1] - ri.times[0])
        ri.start_date = time_util.seconds_to_isostr(ri.times[0])
        ri.end_date = time_util.seconds_to_isostr(ri.times[-1])
        ri.dates = time_util.seconds_to_isostr(ri.times)
        ri.duration_str = time_util.seconds_to_pretty_duration_string(ri.duration)
        ri.backtracking = si.settings.backtracking

        si.msg_logger.progress_marker(f'Added {len(si.class_roles.release_groups)} release group(s) and found run start and end times', start_time=t0)


    def _build_field_group_manager(self, working_params):
        # initialise all classes, order is important!
        # shortcuts
        si.msg_logger.progress_marker('Start  field group manager and readers setup')
        t0 = perf_counter()

        # start with setting up field groups, which set up readers
        # as it has info on whether 2D or 3D which  changes class options'
        # reader prams should be full and complete from oceanTrackerRunner, so dont initialize
        # chose file manager for normal or nested readers
        if len(working_params['class_roles']['nested_readers']) > 0:
            # use development nested readers class field group manager
            if working_params['core_class_roles']['field_group_manager'] is None: working_params['core_class_roles']['field_group_manager'] ={}
            if 'class_name' not in working_params['core_class_roles']['field_group_manager']:
                working_params['core_class_roles']['field_group_manager']['class_name'] = definitions.default_classes_dict['field_group_manager_nested']

        # set up field griup manger, normal or nested
        fgm_params = working_params['core_class_roles']['field_group_manager']
        fgm_params = {} if fgm_params is None else fgm_params
        if len(working_params['nested_readers']) > 0:
            fgm_params.update(class_name= definitions.default_classes_dict['field_group_manager_nested'])

        fgm = si.add_class('field_group_manager',fgm_params)

        fgm.initial_setup(caller=self)

        # tweak settings based on available fields etc
        si.settings.use_geographic_coords = fgm.info['geographic_coords'] or si.settings.use_geographic_coords
        si.settings.use_A_Z_profile = fgm.info['has_A_Z_profile'] and si.settings.use_A_Z_profile
        si.settings.use_bottom_stress = fgm.info['has_bottom_stress'] and si.settings.use_bottom_stress

        si.run_info.is3D_run = fgm.info['is3D']
        if not si.run_info.is3D_run:
            si.settings.use_resuspension = False

        # now setup reader knowing if geographic, if A_Z_profile or bottom stress available,  and in use
        fgm.build_reader_fields()

        si.run_info.vector_components = 3 if si.run_info.is3D_run else 2
        fgm.final_setup()

        si.run_info.hindcast_start_time = fgm.info['start_time']
        si.run_info.hindcast_end_time = fgm.info['end_time']

        si.msg_logger.progress_marker('Finished field group manager and readers setup', start_time=t0)
        si.msg_logger.hori_line()

    # ____________________________
    # internal methods below
    # ____________________________


    def _write_case_info_file(self, d0, t0):
        pgm= si.core_class_roles.particle_group_manager
        info = {}
        ml = si.msg_logger
        elapsed_time_sec = perf_counter() -t0
        info.update(dict(started=str(d0), ended=str(datetime.now()),
                         duration=str(datetime.now() - d0),
                         elapsed_time_sec=elapsed_time_sec,
                         number_particles_released= pgm.info['particles_released'] if pgm  is not None else None ))
        info.update(si.run_info.asdict())
        # base class variable warnings is common with all descendants of parameter_base_class
        d = {'user_note': si.settings.user_note,
             'file_written': datetime.now().isoformat(),
             'output_files': deepcopy(si.output_files),
             'version_info':   definitions.version,
             'git_commit_hash': computer_info_util.get_git_commit(),
             'computer_info':  computer_info_util.get_computer_info(),
             'performance': dict(max_memory_usedGB=si.run_info.max_memory_usedGB, block_timings=[]),
             'errors_warnings_notes': si.msg_logger.msg_lists,
             'working_params': dict(settings = si.settings.asdict() ,core_class_roles={}, class_roles={}),
             'update_timers': {},
             'settings' : si.settings.asdict(),
             'run_info' : info,
             'particle_status_flags': si.particle_status_flags.asdict(),
             'release_group_info': {},
             'scheduler_info': {},
             'core_class_roles_info': {},
             'class_roles_info': {},
             }

        # sweep up any output files from al used classes
        class_info= d['class_roles_info']
        for key, i in si.class_roles.items():
            if i is None : continue
            class_info[key] = {}
            d['scheduler_info'][key] = {}
            d['update_timers'][key] = {}
            d['output_files'][key] = {}
            d['working_params']['class_roles'][key] = {}
            # interate over dict
            for key2, i2 in i.items():
                class_info[key][key2]= i2.info
                d['update_timers'][key][key2] =dict( time_spent_updating= i2.info[ 'time_spent_updating'],
                                                     update_calls= i2.info[ 'update_calls'],
                                                     time_first_update_call=i2.info['time_first_update_call'],
                                                     )
                d['output_files'][key][key2]= i2.info['output_file'] if 'output_file' in i2.info else None
                if hasattr(i2,'scheduler_info'):
                    #todo move scheduler to seperate json file?
                    d['scheduler_info'][key][key2] = i2.scheduler_info

                # full parameters
                p = deepcopy(i2.params)
                if key == 'release_groups' and p['points'].shape[0] > 100:  # don't put release point locations which may make json too big
                    p['points'] = 'more than 100 points for this release group, so  too large for json, read release_groups netCDF file, '
                d['working_params']['class_roles'][key][key2] = p

        # rewrite release groups in net cdf
        d['output_files']['release_groups'] = si.output_files['release_groups']

        d['release_group_info'] = class_info['release_groups']

        # core roles
        class_info= d['core_class_roles_info']
        for key, i in si.core_class_roles.items():
            if i is None: continue
            class_info[key] = {}
            class_info[key] = i.info
            #todo move all output files to si.output_files, not info
            d['output_files'][key] = i.info['output_file'] if 'output_file' in i.info else None
            d['update_timers'][key] = dict(time_spent_updating= i.info['time_spent_updating'],
                                                 update_calls= i.info['update_calls'],
                                                 time_first_update_call= i.info['time_first_update_call'] )
            if hasattr(i, 'scheduler_info'):
                # todo move scheduler to separate json file?
                d['scheduler_info'][key]= i.scheduler_info

            d['working_params']['core_class_roles'][key] = i.params

        keys= []
        times=[]
        for key, f in profiling_util.func_timings.items():
            times.append(f['time'])
            keys.append(key)
            f['msec_per_call'] = 1000*f['time']/f['calls']
            f['% of total time'] = 100*f['time']/elapsed_time_sec

        # add in reverse timing order
        for n in np.argsort(np.asarray(times))[::-1]:
            d['performance']['function_timers'][keys[n]]= profiling_util.func_timings[keys[n]]

        # timer tree, timers still running, eg "Close down", have their time so far
        snapshot = self._timer_snapshot()
        d['performance']['timer_tree'] = snapshot

        # block timings, ie. each timer summed over all places it occurs, in time order
        b = si.timer.totals_by_name(snapshot)
        for key in sorted(b.keys(), key=lambda k: b[k]['time'], reverse=True):
            l = f' {100*b[key]["time"]/elapsed_time_sec:5.1f}% {key} : calls {b[key]["calls"]:4d}, {time_util.seconds_to_pretty_duration_string(b[key]["time"])}'
            d['performance']['block_timings'].append(l)
        d['performance']['block_timings'].append(f'--- Total time {time_util.seconds_to_pretty_duration_string(elapsed_time_sec)}')

        # check numba code for SIMD
        with si.timer('Numba code info'):
            from oceantracker.util import numba_util
            d['numba_code_info'] = numba_util.get_numba_func_info(si)

        case_info_file = path.join(si.output_files[ 'run_output_dir'],si.output_files['caseInfo_file'])
        json_util.write_JSON(case_info_file, d)
        return case_info_file

    def _write_scheduler_info_file(self):
        # todo  complete?
        pass

    def _write_cprofile_results(self,profiler):
        ml = si.msg_logger
        profile_file_name = path.join(si.run_info.run_output_dir, 'cProfile_results')
        ml.progress_marker(f'Saving cProfiler results to file: {profile_file_name} *.txt')
        ml.hori_line()
        profiler.disable()
        # write files with different sort
        with open(profile_file_name+"_tottime.txt", "w") as f:
            stats = pstats.Stats(profiler, stream=f)  # Pass the stream to pstats
            stats.sort_stats("tottime").print_stats()

        with open(profile_file_name +"_cumtime.txt", "w") as f:
            stats = pstats.Stats(profiler, stream=f)  # Pass the stream to pstats
            stats.sort_stats("cumtime").print_stats()

        with open(profile_file_name + "_calls.txt", "w") as f:
            stats = pstats.Stats(profiler, stream=f)  # Pass the stream to pstats
            stats.sort_stats("calls").print_stats()

    def _write_params_as_executed(self,output_files):
        fn = 'params_as_executed.json'
        output_files['params_as_executed'] = fn
        d= dict(settings=si.settings.asdict(),
            core_class_roles= {key:item.params for key, item in
                               si.core_class_roles.items()  if item is not None},
            class_class_roles=dict()
                )
        for role, val in si.class_roles.items():
            d['class_class_roles'][role] = dict()
            for name, item in val.items():
                d['class_class_roles'][role][name] = None if item is None else item.params

        if si.run_info.run_output_dir is not None:
            json_util.write_JSON(path.join(output_files['run_output_dir'], fn), d)















