.. _change_log:

###########################
Change log
###########################

Note: All commits that change either model in- or output in any way are labeled as "breaking changes", excluding bug-fixes


Version '0.5.3.14 2026-12-23'
_______________________________

Bug fixes
---------

#. Release points were being discarded as "outside domain", and particles being killed after a failed triangle walk.
   The initial cell search only tested the triangles attached to the nearest node, which misses the containing triangle on meshes with skinny triangles.
   It now walks across triangles from the nearest node, and retries from the next nearest nodes if the walk stops at a concave domain boundary.
#. ``BinomialDecay`` was slow and decayed large counts too fast.
   Numba's binomial random numbers took time proportional to the count (2 ms per particle per time step for a count of a million)
   Reimplementation based on numpy's algorithm.


Version '0.5.3.13 2026-12-21'
_______________________________

Bug fixes
---------

#. Fixed hindcast files being read in the arbitrary order the file system lists the files, not in time order.
   

Version '0.5.3.12 2026-12-21'
_____________________________

Breaking changes
----------------

#. The default time integration is now second order Runge-Kutta (RK2), previously fourth order (RK4).
   RK2 needs half the velocity interpolations and cell searches per time step, and with linearly interpolated velocity fields RK4 does not improve accuracy over RK2.
   `Mørk, Nordam and Rühs (2025) <https://doi.org/10.5194/gmd-18-7831-2025>`_ showed that RK4 with linear interpolation only reaches second-order accuracy,
   and the `KELP v1.0 <https://doi.org/10.48550/arXiv.2611.18528>`_ preprint (Kuznetsov et al., 2026) found RK2 and RK4 gave the same error with linear time interpolation,
   and uses RK2 as its default. See :doc:`integration methods </documentation/features/integration_methods>`.
   To reproduce results of earlier versions set the solver parameter ``RK_order=4``.
#. A model ``time_step`` longer than the hindcast time step now raises an error.
#. Numba's ``fastmath`` mode is no longer supported. The setting ``NUMBA_fastmath`` is now obsolete and raises an error.

New features
------------

#. New ``BinomialDecay`` trajectory modifier. 
   It decays an integer count particle property carried by each particle, e.g. DNA copies or individuals per particle, and kills the particle once its count reaches zero.
#. Hindcasts are now checked for consistency when they are cataloged. 
   An error is raised if some variables have a different number of time steps than the others (e.g. missing files for a variable, use the reader parameter ``drop_variables`` to ignore them),
   or if a dimension has different sizes in different files (e.g. files downloaded with different settings).
#. New reader parameter ``hindcast_catalog_cache_file``.
   The catalog of hindcast files, variables and times is saved to this JSON file and read from it in later runs, which speeds up start-up for hindcasts with many files.
#. Run timings are now reported as a tree, e.g. "Time stepping / RK integration / Find horizontal cell", 
   so code called from several places is timed separately for each caller. 

Bug fixes
---------

#. Unknown class parameters are errors again. Since v0.5.3.5, misspelled or unknown parameters of classes (e.g. ``max_count_per_particles``
   instead of ``max_count_per_particle``) were ignored without notice, so the run used the default value. Obsolete class parameters were
   also accepted without an error, and deprecated ones without a warning.
   **Scripts with a misspelled class parameter, which ran in earlier versions, now stop with an error.** Settings were always checked and are not affected.
#. Fixed regridding of LSC and S-layer vertical grids to sigma levels (reader parameter ``regrid_z_to_sigma_levels``, on by default, e.g. SCHISM, FVCOM and Delft3D FM)
   using the tide of the wrong hindcast time step to adjust the bottom-layer velocity, whenever a hindcast buffer fill did not start at the
   beginning of the ring buffer (`GitHub issue #29 <https://github.com/oceantracker/oceantracker/issues/29>`__).
#. Fixed time steps using stale values from the hindcast ring buffer (``time_buffer_size``).
   When the model time step did not evenly divide the hindcast time step, a time step that crossed into the next hindcast interval could read velocity, tide, water depth and dry cells
   from a hindcast time step already overwritten in the buffer.
   The buffer is now checked and refilled at every Runge-Kutta sub-step, and the hindcast time step before a given time is found correctly when the time is exactly at a hindcast time.
   (`GitHub issue #30 <https://github.com/oceantracker/oceantracker/issues/30>`__)
#. Fixed the setting ``NUMBA_cache_code`` being ignored. Compiled code is now cached on disk when it is ``True``, except in ``debug`` runs,
   which always compile fresh code with bounds checking.


Version '0.5.3.11 2026-11-19'
_____________________________

Bug fixes
---------

#. Fixed the connectivity of age-based statistics with ``max_count_per_particle`` being too small by a factor ``age_bin_size/update_interval``.
   The connectivity now uses the new unique-per-age-bin counts as denominators when ``max_count_per_particle`` is set.
#. Manually updated particle properties were not set to their initial value when a particle was released.
   New particles were given zeros (after a particle buffer expansion) or the values of a particle removed from the buffer after it died.
   This affected e.g. ``max_count_per_particle`` in statistics (new particles could inherit a count and never be counted), event logger flags,
   ``SettleInPolygon``, and properties drawn at release.
#. ``TerminalVelocity`` with a ``variance`` gave every particle a terminal velocity of zero, as the individual values were never drawn.
#. ``LogPolygonEntryAndExit`` never updated which polygon particles are inside, so it only logged spurious entries into the first polygon.
#. ``DownstreamPointRelease`` did not record its release pulses, so the age-based "released" counts were zero for these release groups.
#. Runs crashed when the ``max_particles`` setting was reached, now the release pulses which would exceed ``max_particles``
   are not released, with a strong warning when the first pulse is not released.

Version '0.5.3.10 2026-11-04'
_____________________________

Breaking changes
----------------

#. Overlapping polygons in polygon statistics now raise an error. 
   Previously, particles in an overlap were only counted in the last of these polygons.

New features
------------

#. Major speed-up for polygon statistics, polygon releases and other polygon classes.
   Inside-polygon search now runs in parallel and only checks polygon edges in the particle's y-strip,
   making it less sensitive to vertices counts. 
#. Readers now accept hindcasts where some variables are not present throughout the full time window,
   but drops those variables.
#. Parallelised the vector-magnitude particle properties (e.g. velocity magnitude) and the resuspension jump.

Bug fixes
---------

#. Fixed an error in the calculation of the vertical diffusivity step when a time-varying vertical diffusivity (``A_Z_profile``) is used.
   This changes vertical particle positions in 3D runs with an ``A_Z``.
#. The counter for ``max_count_per_particle`` being incremented to frequently, 
   based on when a particle could have been counted, rather when it was counted.
   Particles could use up their counts before they were counted anywhere.
#. Fixed custom particle properties being updated twice in the release time step.
#. Fixed unnamed age-based gridded stats being written to files with time-based file names.
#. Fixed the order of polygons getting shuffled when loading stats with the OceanTracker output reader.
#. Re-added the ``polygon_list`` output to age-based polygon stats files, which was accidentally dropped in v0.5.2.0.
#. Fixed block timings adding up across successive runs in the same Python script.

Misc.
-----

#. Corrected the description of the ``use_A_Z_profile`` setting.
#. Fixed the user-written particle property in tutorial H (``my_part_prop.py``) inheriting from
   ``_BaseParticleProperty`` instead of ``CustomParticleProperty``. As a result, its ``update`` method was never called.

Tests
-----

#. Added validation tests for the vertical random walk with an ``A_Z`` profile, checking that a well-mixed water column
   stays well-mixed (Visser 1997). These use the new ``validation`` pytest marker (``pytest -m validation``).
#. Added unit tests for ``max_count_per_particle`` and for particle properties being updated once per time step.


Version '0.5.3.9 2026-10-05'
____________________________

Breaking changes
----------------

#. The vertical random walk with an ``A_Z`` profile now evaluates the random step size at a half-step
   advected position, following equation (6) of Visser (1997). This changes vertical particle positions
   in 3D runs that use a vertical diffusivity profile.
#. The default for numba ``fastmath`` when ``NUMBA_FASTMATH`` is not set in the environment changed from
   ``True`` to ``False``. This matches what runs already used in most cases, but can change results
   at floating-point round-off level.

New features
------------

#. The ``DistanceTravelled`` particle property now works for runs in geographic coordinates. It is
   also parallelised.

Bug fixes
---------

#. Fixed a major bug in the metre-to-degree conversion for runs in geographic (lon/lat) coordinates.
   The degrees-per-metre factor for longitude was multiplied by cos(latitude) instead of divided by it,
   The error affected east-west advection and dispersion, triangle areas, ``radius`` releases and gridded stats cell areas.
   The bug had been present since native geographic coordinate support was added (first released in v0.5.2.0).
   **Users who ran in geographic coordinates should re-run their simulations.**
#. Fixed ``turn_on_write_particle_properties_list`` and ``turn_off_write_particle_properties_list``
   being ignored for some particle properties, e.g. vector-magnitude properties.
#. Fixed a slow-down in particle statistics when ``max_count_per_particle`` is set. Counting and killing
   maxed-out particles is now done in parallel numba code.
#. Fixed statistics classes ending up with a generic name (e.g. ``particle_statistics_0000``) when the
   class sets a default ``name`` as a string.
#. Statistics now check ``particle_property_list`` after all classes are set up. 
   Properties added by other classes are therefore recognised.
#. Fixed state leaking between consecutive runs in the same Python process (e.g. in the test suit or continued runs)
#. Fixed numba compile options (fastmath, caching, parallel) depending on which modules were imported
   first. A warning is shown if a run requests options that differ from those already in use.

Misc.
-----

#. Hydrodynamic grids in geographic coordinates that reach within 5° of a pole now raise an
   error, because the longitude conversion is singular at the poles.


Version '0.5.3.8 2026-08-31'
____________________________

New features
------------

#. Added a SHYFEM reader, supporting triangulation via``element_index`` or a companion ``.grd`` file.
#. Re-added the ``relative-to-{geoid,surface,bottom}`` functionality to 3D gridded stats.
#. Added a ``cProfile`` option to run settings, and cProfile output files are now sorted
   by cumulative time and call count to make them easier to read.

Bug fixes
---------

#. Fixed Delft3D-FM reader failing in 2D mode due to ambiguous variable selection when looking up the water depth field.
#. Fixed z-layer hindcasts (e.g. GLORYS, DELFT3D) interpolating vertical particle
   positions incorrectly in single-depth-layer cells at high tide.
#. Fixed the map scale bar being broken for longitude/latitude coordinates.
#. Fixed a significant slow-down in ``_compute_released_age_demographics`` caused by
   unnecessary numpy ``asarray`` operations, which had made age-based particle statistics
   much slower than they should be (introduced in bc8d33e2 in v0.5.3.6).
#. Fixed FVCOM reader failing when using projected (x,y) coordinates while the file's
   lat/lon coordinates were all zero.

Misc.
-----

#. Improved hindcast file validation and reader configuration.
   The hindcast reader now provides clearer diagnostics when required variables are missing.
   Simplifies reader setup by replacing internal info variables with explicit parameters
   Introduces a ParameterMapAlternativesChecker framework for validating user-supplied file mapping parameters.
#. The release date is now stamped into the package at build time (via ``generate_build_info.py``) and shown at startup, replacing the previous PyPI lookup which reported upload time and required network access. Installs from a source checkout show a "dev build, commit <hash>" line instead.
#. Pip-installed copies without a git repository no longer print ``fatal: not a git repository`` on every import.
#. Fixed version parsing crashing on import for standard three-part version numbers (e.g. ``0.6.0``)
#. Message logger no longer checks for presence of a doc URL before displaying it.
#. Dropped the ``pyarrow`` dependency.
#. Fixed several bugs in exception handling that could mask the underlying error.
#. Changed the default of ``kill_when_max_counted`` in particle statistics to ``False``.

Tests
-----
#. Added a reader test for variable remapping in schism
#. Added unit tests for the SHYFEM reader, including hindcasts for both the
   element-index and ``.grd`` triangulation paths.
#. Added unit tests covering the re-added ``relative-to`` gridded stats functionality.


Version '0.5.3.7 2026-05-18'
____________________________

Bug fixes
---------

#. Fixed issues in Delft3D reader:

   #. Fixed DELFT3DFM reader not working in 2D mode
   #. Fixed water depth calculation.
   #. Improved handling of dry nodes: NaN tidal values (which the hindcast uses to
      indicate dry nodes) are now replaced with bed elevation + 5 cm so that dry-cell
      detection and tidal interpolation never encounter NaN values.
   #. Improved water depth variable detection to handle naming differences across
      DELFT3DFM versions (now checks for both ``mesh2d_bldepth`` and ``mesh2d_node_z``;
      sign is corrected automatically depending on which variable is present).
   #. Added ``nmesh2d_layer`` to the list of recognised z-dimension names so that 3D
      hindcasts using that dimension are correctly identified.

#. Fixed a inaccuracy in calculating the Barycentric coordinates of particles at release if the kd-tree guess was incorrect


Version '0.5.3.6 2026-04-20'
____________________________

Features
--------

#. In the context of the connectivity rework:

   #. Re-added the automatic calculation of time-based connectivity back in.

   #. Changed the default behavior for writing the connectivity to disk. 
      Previously we only wrote the counts "counts" and "all alive" to disk, while the connectivity was calculated on-the-fly while loading the stats.
      Now we also write the connectivity to disk during model runtime to make the connectivity more accessible to users that prefer to not user OT post-processing tooling.
      However, this effectively doubles the file size.
      Hence, we added a parameter to disable writing the connectivity to disk ("write_connectivity")

   #. Added three new features to the connectivity (see "tutorials_how_to/I_connectivity"):

      #. The option to select between "all alive" or "all released" as the normalizing denominator ("connectivity_denominator") of the connectivity.
      
      #. Added the option to specify how often a particle shall be counted ("max_count_per_particle")
         and whether the particle should be removed from the simulation after counting ("kill_when_max_counted")

      #. Added the option to add a counting probability ("counting_probability").
   
#. Statics `update` methods now returns the indices of counted particles.
   This enables children-classes' `update` methods to act on counted particles.

#. Added performance tests into the release pipeline that are written to "tests/performance_results/history.json"

Bug fixes
---------

#. Fixed an issue with the SCHISM reader breaking when using numpy > 2.0

Misc.
-----

#.  replaced hincast_info.json with hindcast_catalog.json in preparation to a hindcasts cataloge caching functionality


Version '0.5.3.5 2026-03-24'
____________________________

Breaking changes
----------------

#. Reworked GLORYS/NEMO/CMEMS-reader.
   The previous implementation used the same triangulation method as the ROMs reader did,
   which made use of "masked" coastal cells.
   This effectively results coastal triangles to be effectively disabled as velocities were interpolated with nan's,
   causing particles within these triangles to not move.
   The new triangulation now follows the coastline as described by the "land_mask" exactly resulting in particles moving as expected.


Bug fixes
---------

#. Status counts (e.g. how many particles are currently "stranded_by_tide" were off,
   causing both the screen output to be incorrect 
   and stopped the "buffer clean" that was triggered by large number of dead particles to work.


Version '0.5.3.4 2026-02-25'
_____________________________

Bug fixes
---------

#. Continuing runs with partial hindcast incorrectly truncated releases causing releases only to happen in the first partial run
#. Continuing runs did not correctly reopen stats files during restart causing runs to fail

Tests
-----
#. Added partial hindcasts for unit tests and the corresponding "run"-tests
   

Version '0.5.3.3 2026-02-17'
_____________________________

Breaking changes
----------------

#. The input parameter structure for gridded stats has been reworked.
   The parameters "grid_span" and "grid_size" have been deprecated and been replaced
   with "span_x","span_y", "rows", "cols" to avoid ambiguity and make it consistent 
   between geographic coordinates i.e. longitude & latitude and projections with
   coordinates in meter.
   "span_x" is being split into "cols", "span_y" into "rows".
   Both span_x and span_y are in the unit of the underlying grid (e.g. degree or meter),
   and we no longer enforce an odd number of rows and columns.

#. The connectivity calculation has been reverted to use "count_all" as a denominator instead of the "count_released".
   We will attempt to provide an somewhat more extensive discussion of different "connectivity" definitions in the future
   and provide a set of options to chose from.

Bug fixes
---------

#. The number of released particles that been written into the stats output has been incorrect,
   causing connectivity values to be wrong (presumably since '0.5.2.55 2025-12-10')
#. Fixed an error in downstream releases where the horizontal surface velocities velocities where incorrectly calculated.
   

Features
--------

#. "Continue"-feature that enables time-chunking runs now handles incomplete hindcasts.
   E.g. each time chunk requires only the hindcast for that time window.
   However the "overlapping" model time step needs to be availble both to the continuable and the continued model run



Version '0.5.3.2 2026-02-09'
_____________________________

Hotfix
------

#. Fixed "download_hindcast_data_for_tutorials" to now correctly deal with git lfs files



Version '0.5.3.1 2026-01-27'
_____________________________

Breaking changes
----------------

#. Removed adding the "output_file_base" prefix to the output files to simplify and shorten output file names

Bug fixes
---------

#. Fixed GriddedStats2D_timeBased_runningMean produced incorrect output (essentially the same as GriddedStats2D_timeBased due to incorrect class inheritance)

Misc.
-----

#. Added "F" tutorial to illustrate how to work with hydrodyn. data output
#. Renamed DevNestedFields - for nested grid support - to NestedFields
#. Reworked, and simplified screen output messenger.
#. Added links to the documentation into screen output
#. Fixed broken links in readme
#. Many minor documentation and screen output changes


Version '0.5.3.0 2026-01-15'
_____________________________

Breaking changes
----------------

#. removed "file_output_base" from start of output file names to aid restarts, this may break users code that reads outputs as file name structure has changed
#. parameters "file_output_base" and "root_ouput_dir" are deprecated (replaced by "run_ouput_dir"), and do not appear in case info.json etc. OT  will still work with these old param with warnings. They will be removed in a  future version
#. change in numerical output due to a bugfix in finding the correct time step interpolation (> instead of >=).

New features
------------

#. Added "continue feature". Model runs that have been configures as "continuable" can now be continues. I.e. the model run can be extended.
#. Reworked docs. Cleaned it up, added new description, changed theme.

Bug fixes
---------

#. fractional_time_steps renames weighed_time_steps everywhere
#. fixed bug in fix for finding hindcast time step



Version '0.5.2.56 2026-01-08'
_____________________________

New features
------------
#. Added reader for CSRIO all Austrialia Schism model



Version '0.5.2.55 2025-12-10'
_____________________________

Bug fixes
---------
#. Vertical grid interpolation in z-type grids changed, to handle surface cell correctly
#. Fixed broken documentation github action

New features
------------
#. Added GLORYS/NEMO hindcast to unit test


Added average part. prop.  to stats netcdfs
Added connectivty calc. to netcdf only for age based stats

Version '0.5.2.54 2025-12-09'
_____________________________


Breaking changes
----------------
#. Removed "connectivity_matrix" from time timeBased GriddedStats as it had no clear interpretation. Use ageBased stats calculate connectivities.

Bug fixes
---------
#. The span of gridded stats was slightly misaligned by half a grid cell. Output shape remains the same but the exact values will have changed slightly.
#. Ring buffer for "backtracking" was misaligned by one model time step

New features
------------
#. Added several new unit tests 

Misc.
-----
Rebulid stats  use mutiple inheritence
Added average part. prop. to stats netcdfs

Version '0.5.2.53 2025-10-30'
_____________________________

Breaking changes
----------------
#. Changed required parameters for ageBased GriddedStats. 'max_age_to_bin' & 'age_bin_size' are now required to avoid confusion.
#. For overlapping polygons - which is not yet properly supported - the behaviour has changed. Now the particle is assigned to the last checked polygon instead of the first if it is contained both.

New features
------------
#. Added "hotstart" capabilities. OT can now be configured to write "states" at fixed time intervals from which the simulation can be restarted.
#. Added gridded running average statistic (GriddedStats2D_timeBased_runningMean) which can be used to reduce output file sized (i.e. if writing all stats time steps is to large)
#. Added "DownstreamPointRelease" class to release particles a fixed user defined distance downstream based on the local instantaneous flow direction.
#. Started moving from "custom testing suit" to pytest to make development for new devs easier.

Bug fixes
---------
#. is_inside in InsidePolygon to calculate e.g. polygon based stats used an old method. New one should be significantly faster. 
#. fixed several issues in Delft3D reader

Misc.
-----
#. Removed forecasted_number_alive and cumulative_number_alive from release_group.info to reduce runInfo.json file size


Version '0.5.2.52 2025-10-01'
_____________________________

Hotfix
-------
#. base __init__ was using a circular import that broke "import oceantracker"


Version '0.5.2.51 2025-09-01'
_____________________________

Breaking changes
----------------
#. Radius release around a point is now a separate class from point release
#. Changed default of track writer to write output in "rectangular form" instead of "compact form" for easier user post-processing
#. On-the-fly statistic output file names are slightly different from the last version, due to some internal restructuring

New features
------------
#. Added a "restart" feature to pick up a simulation after a crash. Simulations now occasionally write simulation states to disk. Not yet implemented for on-the-fly statistics.
#. Faster writing of compact track files through the use of chunking
#. Timing for major blocks are given on output screen at end of run

Bug fixes
---------
#. Grid release bug for more pulse size > 1 fixed

Misc.
-------

# missing L in name of delft3d reader class added
# made more robust converstion of time to hindcast to

Version '0.5.0.000 2024-12-20'
______________________________

Faster and simplified internal structure

New features
--------------------
#. Now uses threaded parallelism exploiting al physical processors by default, so "case" and "case_list" are no longer used, processors setting ca be use to use fewer cpus thanall physicl cores

#. Now works in natively geographic coords if hindcast is in geographic coords. If using geographic coords all inputs
must also be groegraphic in (lon, lat) order, eg. release points, polygons, stats etc.

#. gridded_statistics module renamed gridded_statistics2D in prep for 3D versions

#. particle stats params status_min, _max are obsolete replaced by status_list

#. Most expensive step in 3D finding vertical cell is now 5 times faster, so code net 2-3 times faster, as by default regrids  3D data to uniform Sigma grid, to speed vertical cell search by factor of 5. Original slower native vertical grid short vertical walk search still available.

#. By default uses diffusivity vertical profile for A_Z in random walk if variable mapped to A_Z_profile is found in the hydro file

#. Re-suspension by critical friction velocity, uses bottom stress to calculate friction velocity field if variable mapped to bottom_stress is found in the hydro file, if not uses near seabed velocity

#. Now reads new Schism v5 multi-file output, where 3D fields are in separate files

#. In helper method in add_class "name" is  now optional, will auto name eg ParticleRelease_0001

#. Can auto detect if hydro-model has lat lng cords, by looking at bounds of grid coordinates.

#. If hydro model is in geographic coords all inputs can now be in lon, lat, eg release locations, stats grid location and size. Currently outputs are in a meters grid, UTM or user given ESPG code. Future versions will work natively geographic coords, ie both inputs and outputs.

#. Release group now has options to release at bottom or sea surface, with optional offset.These override any given z release values.

#. Floating particle trajectory  modifier, forces particles to follow free surface

#. Can now use short class_names,eg 'PolygonRelease' instead of 'oceantracker.release_groups.point_release.PolygonRelease' for OTs inbuilt classes

#. Checks full class name is of the right type/role, to prevent using a class in the wrong role

#. All on the fly stats. can restrict particle counting within given z range and also a given water depth range

#. Now exits with error if any the release group start time is outside time range of hindcast

#. Setting display_grid_at_start plots grid as a check, clicking on image will print coords in console to use as release points

#. Release group data now writen to separate file for each case, to use

#. For coders using IDEs (Pycharm, VS code) the shared info structure variables and methods now auto completes/hints variable/method names, with doc_strs where available.

#. use of xarray to read individual files

Behaviour changes
______________________________________________________________

#. message logger fatal_error flag is now "error" flag, exit_now flag is "fatal_error".

#.  All user give intervals are now rounded to the an integer number of particle tracking  time steps after the models starting time,
    eg. release_interval, update_interval( particle statistics and others)
    As these updates can only happen at a model time step.

#. core particle property "particle_velocity" removed in favour of "water_velocity" property to remove ambiguity

Known breaking changes- ask for help if needed to transition
______________________________________________________________


#. Reader param load_fields replaces 'field_variables' param, to load variables to names used internally. These internal names may be mapped to file variables in  new  'field_variable_map'. If a special variable, eg concentration field, no map is needed.

#. z range parameter for release and stats, replaced by z_min and z_max, warning is given

#. the frozen particle status name is now stationary, the numerical value remains the same, it is rarely used and is not the same status as stranded by tide

#. post_processing read and plot code has moved, so import statements need to change. read code imports are now ``from read_oceantracker.python import *`` and for plots ``from plot_oceantracker import *``

#. Matlab code to read output is now in read_oceantracker.matlab

Breaking changes for coders

#. For coders getting parameter  argument mis-matches on update methods, all class update methods of part_prop and modifiers now have a n_time_step as the first parameter, the particle tracking time step starting at zero. This is the clock tick of the code, is used to more precisely take actions, and avoid situations such as the model time step in 3600sec, and the user request a 4000sec release interval, which currently result in periodic unequal release intervals and double pulses. So that methods like update(time_in_sec, active) become update(n_time_step, time_in_sec, active). Not all update methods will use these time syncing variables, but some variants may.

#. Shared info is done by  "import from oceantracker.shared_info import SharedInfo as si", old way si = self.shared_info still works

#. shared_info.classes is deprecated, eg si.classes['particle_properties'] is now si.roles.particle_properties, where more than one class can be added. and   si.classes['particle_grop_manager'] is si.core_roles.particle_grop_manager. The .class[name] approach still works for now.

#. all control vaiables and settings used during run moved from si.(name) to si.run ifo.(name) auto completes in IDEs, eg si.backtracking is now si.run_info.backtracking

#. particle status flags are all on si.particle_status_flags and auto complete, Can use si.particle_status_flags.moving or  si.particle_status_flags['moving']

Internal changes
_________________

#.


Version 0.4 Major upgrade
_________________________

Major upgrade to simplify use and parameter in repose to user input. This has breaking changes, happy to help with transition. Tried to include all changes which affect use of parameters in this upgrade

Main new features
--------------------

#. tutorials/how to notebooks to help with getting started ( in draft form).
#. "helper class" to build parameters without using dictionaries, using keyword arguments of two methods of helper class.
#. "spell checker" for param names and particle property names with suggestions
#. faster start up with improved grid outline builder
#. automatically determine hindcast file type from variables in the file, if reader class_name param not given
#. FVCOM and ROMS readers working
#. optional vertical dispersion from model vertical eddy viscosity profile.
#. If no particles active, will freerun until some are released, allows particles to be released for one season per year, with a max age, and run will skip between years
#. Only have conda install instructions
#. resuspension is core role which is always added to 3D runs (with critical fic. vel=0, by default), no longer need to add as trajectory modifier nor add a friction vel field

Known breaking changes- ask for help if needed to transition
______________________________________________________________

#. new flatter parameter structure
#. solver sub-stepping replaced by time_step in seconds param
#. writer output step count replaced by update_interval time for writing
#. only use compact mode track file format, python and matlab code will still read/convert track data to rectangular output.
#. adding a resuspension trajectory modifier, or friction vel. field

Internal changes
_________________

#. reader uses ring buffer based on hindcast step mod buffer size,  needed for shared reader development


Version 0.3.03.000 2023-01-03
_____________________________________

New features
--------------------

#.  FVCOM reader built and passed tests so far
#. ROMS reade started but not workng
#. time variable grid data, eg zlevel, dry_cell flag have moved from from  reader variables to reader.grid_time_buffers

Changes
--------------------

#. non-varying grid data is shared memory amongst cases, no change to how grid variables are accessed
#. caserunner grid variables and buffers are  built from reader_build_info, as step towards developing a shared reader

Version 0.3.01.04-06, Oct 04 2022
_____________________________________

New features
--------------------

#.?? internal rebuilt of buffered reader, as step towards using ring buffer needed for share reader

Changes
--------------------

#. internal rebuilt of buffered reader, as step towards developing ring buffer for hindcast needed for share reader
#.  grid variable now attached to reader, ie si.grid is now si.classes['reader'].grid
#. changed reading of hindcast variables to normally avoid temporary copies  and be read direct into place to smooth out memory demand
#. by default x_last_good is no longer written to tracks file

Bug fixes
--------------------

#. trapped error with warning if netcdf chunk size of tracks file variable is over 4gb

Version 0.3.01.02 Sept 13 2022
________________________________

New features
--------------------

#. Added residence count particle statistic, counts number of particles still inside designated release polygon at given time inervals, . Can be used to find residence time with release polygon, eg residence time in an estuary. See new demo 10

Changes
--------------------

#. in stats classes count_staus_equal_to and count_status_greater tha, replae by 'count_status_in_range' param, see github pages
#. post proceesing plot_heat_maps module now names plot_statistics

Bug fixes
--------------------

#. ??


Version 0.3.01.00 Sept 6 2022
_____________________________

New features
--------------------

#. 3D water_velocity in bottom bin  now uses loglayer interpolation (as in schisim), by adjusting fraction of cell to make linear vertical interp behave like log layer interp
#. improved re-suspension physics
    * resuspension jump size, size is now based on friction velocity so varies with flow speed, eq 9.28 in book Lynch : particles in the coastal ocean
    * resuspension jump size is adjusted for terminal velocity/fall velocity
    * friction velocity is now a user field ( no longer a user particle_property, see below change) based on log layer in bottom cell velocity and z

#. Track animation colours dry cells, tracks_writer adds grid dry cell data to file, set tracks_writer param 'write_dry_cell_index' to false to stop writing dry cell data

Changes
--------------------

#. class AddTerminalVelocity is now TerminalVelocity in module oceantracker.velocity_modifiers.terminal_velocity
#. friction velocity is now a custom field (no longer a particle property), to do resuspension user must now add friction_velocity to custom field parameter list,eg 'fields' : [{'class_name': 'oceantracker.fields.friction_velocity.FrictionVelocity'}],
#. removed polygon release zmin, zmax params, added zrange param for both point and polygon releases, so 3D releases random in this range
#. tidied up particle release time span calc.
#. ???

Bug fixes
--------------------

#. divide by zero in depth cell search when grid has zero vertical thickness
#. fixed- could  not read uncommented hgrid.gr3 files  for open boundary data, can now read whether hgrid file is with or without trailing comments on lines giving

Version 0.3.00.23 30/7/22
_____________________________


New features
--------------------

#. added ability to split track output files into blocks with given number of time steps per file
#. added individual timers to stats, events classes written to case info file

Changes
--------------------

#. re ordered to ensue last time step is written to tracks files

Bug fixes
--------------------

#. ??




Version 0.2.774 20/7/22
_____________________________


New features
--------------------

#. polygon release only releases into wet cells, not just those inside domain
#. added pages giving full most of default parameters for each class to doc

Changes
--------------------

#. Restructured to move all core classes up one level and delete core dir
#. changes to make dir names and class names match parameter names
    * folders interpolators now interpolator, affects class imports
    * folders readers now reader, affects user class imports
    * particle_velocity and velocity_modifiers param now velocity_modifiers
    * internally interp is now interpolator


Bug fixes
--------------------

#. reintroduced a lost feature, that blocked movement of particles into dry cells


Version 0.2.772 11/7/22
_____________________________

1) Name changes for split  and cull classes and module names
2) oceantracker_main is now just main and running is now  just main.run(params)
3) move input_dir param from shared_params to a reader param 


Version 0.2.768 01/7/2022
_____________________________

1) fixed bug in calculating depth average velocity, which meant it was zero and resupension would not happen for non zero critcal frict vel
2) created _base_reader and simplified reader as basis for making a structured grid reader

Version 0.2.760, 28/6/2022
_____________________________

1. bug fix: where velocity modifiers were not being used after restructure, eg terminal velocity
2. added open boundary condition, die on exit, for schism if hgrid file is available
3. split post_processing into two sub folders, plotting and readoutputfiles, ploting is now slit into subfiles, eg plot_tracks
4. plot_tracks, fraction_to_plot, has moved to reading of output data to become load_particle_track_vars(.., fraction_to_read=0.1)
5. particle status flags 'stranded_Bytide' is now 'stranded_by_tide', 'stranded_onBottom' is 'on_bottom', values also changed, 6.   'stranded_by_tide': 3,  'on_bottom': 6, to make it easier to set  hierarchy of movement
   (this affects split status greater than a given value and "count_status_equal_to"), 
6. To make it easier for user and future proof,  status flags are now passed by name, not value, possible names are ['unknown', 'notReleased', 'bad', 'outside_domain', 'dead', 'frozen', 'stranded_by_tide', 'on_bottom', 'moving']
7. rebuilt tidal stranding to be based on total waterdepth < min_depth, code relating to dry cells, that was used for stranding, deleted
8. merged calaculate velocity by add_modifiers into solver  core particle_velocity class now gone
9. sharedinfo.class_interators_dict is now sharedinfo.class_list_interators 
10. brought field class, eg friction velocity, into line with initialize from parameters, as for all other classes
11. total water_depth feild added automatically, using zlevels if available, otherwise tide and water depth ( as schism "tide" is not always top z_interface in dry cells)
12. added shared_params['use_numpy_random_seed'] boolean, for testing only!
13. (not yet working in linux) ?? short version of long class names eg, 'class_name': 'oceantracker.particle_release_groups.polygon_release.PolygonRelease', with the oceantracker package can optionally use class name only, eg PolygonRelease, this requires
14. added ability for any class to add the fields or particle properties they need to operate
15. particle and other numba utilities have move to util subfolder of pariticle_properties, as have field util etc...

Version 0.2.751, 22/6/2022
_____________________________

1. Addition of triangle based concentrations fields required more uniform way for coding users to cite all classes by name, (as already done for particle and fields ) , so as to use their values in altering particle behaviour, so class referencing and iteration are now split
   - All classes can now be accessed by name through self.shared_info.classes , eg self.shared_info.classes[‘solver’] or self.shared_info.classes[‘particle_properties’][‘x’],
   - Classes which don’t require a name and none is give generic  name “unnamed001” or unnamed002 etc  based on the sequence they are added in parameters
   - The ability to iterate over sets of classes and sub sets of these classes is now separated to dicts contained in self.shared_info.class_interators, eg to iterate over different types of particle properties

2. Case numbering/sequence numbering/file names numbering, eg for class lists , eg stats, events, are now more intuitive 1 base, so first stats file has index 001, not 000, and plotting needs to use nsequence = 1 to get the first
3. Plotting heatmaps and concertation fields, can now gourad shade concentration fields, which requires as conversion from face to node values in the code 
4. Param key 'user_onfly_particle_statistics' is now 'particle_statistics'
5. Param key 'user_derived_fields' is now 'fields'
6. “user”  tags of folders and params were not needed from user perspective, so all are now gone
7. Added load_output_files.get_case_info_files_from_dir(dir_name) to load all case files in folder, with None for any missing cases, optionally can select one case, with first case is case=1
8. Note run_output_folder is deted are start of run, but using shared_param “add date to folder name”  will persevere todays work in a folder tagged with date
9. All file  and module names are lower case (to avoid issues where linux is not always case sensitive, as is git which is case insensitive to file names by default, but python is case sensitive) and Classes are camel case which is a python convention
10. Almost a full check on params is now done on start up before cases are spawned
11. Error/warning handling and recording mechanics have been rewritten from scratch 
12. Plotting: animate_particles and plot_tracks now have fraction_to_plot,  which only plots a randomly chosen fraction of the tracks