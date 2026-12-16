from matplotlib.pyplot import title

from oceantracker.main import run
from oceantracker.plot_output import plot_tracks
from oceantracker.read_output.python import load_output_files
from oceantracker.util import  cord_transforms
from os import path
import numpy as np
import argparse


def default_params():
    params = { 'user_note' : '',
        'debug' : True,
        'time_step': 1800,
        'dev_debug_plots' :False,
        'max_run_duration': 5. * 24 * 3600,
        'write_tracks': True,
         'use_A_Z_profile': False,
        'output_file_base': None,
        'root_output_dir': None,
        'particle_properties': [{'name':'part_decay',  'class_name': 'AgeDecay',
                                'decay_time_scale': 1. * 3600 * 24}],
        'release_groups':[ {'name':'P1', 'points': [], 'pulse_size': 10,
                             #     'coords_in_lat_lon_order': True, # only used if hydro-model is in
                                'release_interval': 1800,'z_min':-2.},
                            ],
        'dispersion': {'A_H': .1, 'A_V': 0.001},
        'reader': {'file_mask':None,
                   'input_dir': None,
                   # 'field_map': {'ECO_no3': 'ECO_no3'}, # fields to track at particle locations
                   },
        'nested_readers': [],

        'resuspension': {'critical_friction_velocity': 0.00}
        }

    params['tracks_writer']= dict(turn_on_write_particle_properties_list=['n_cell','nz_cell','bc_coords','water_velocity'])

    return  params

def get_case(n_case, args):
    max_days = 5
    ax = None

    nested_readers=[]
    hgrid_file=None
    time_step=600.
    terminal_vertical_vel= .0
    pulse_size = 10
    use_open_boundary = False
    reader= None
    is3D=True
    water_depth_file = None
    poly_points=None

    params= default_params()
    show_grid = False
    geo_cords= False

    match n_case:
        case 100:
            root_input_dir = r'Z:\Hindcasts\NZ_region\2024_OceanNumNZ-2022-06-20'
            output_file_base = 'NZnational'
            file_mask = 'NZfinite*.nc'

            x0 = [[1750624.1218, 5921952.0475],
                  [1814445.5871, 5882261.7676],
                  [1838293.4656, 5940629.8263],
                  [1788021.4244, 5940860.2283]
                  ]
            ax = [1727860, 1823449, 5878821, 5957660]  # Auck
            title = 'NZ national test'


        case 121:
            root_input_dir = r'Z:\Hindcasts\UpperSouthIsland\2020_MalbroughSounds_10year_benPhD\2009'
            output_file_base = 'SoundsBen_Phd'
            file_mask = 'schism_marl2009*.nc'
            x0=[[-40.788387332710876, 172.8418709119585],
                [-40.905652106497435, 173.88863555540422]]
            x0 = cord_transforms.WGS84_to_NZTM(np.flip(np.asarray(x0), axis=1)).tolist()
            ax = None # Auck
            title = '2020_MalbroughSounds_10year_benPhD'

        case 141:
            #schism v5,
            root_input_dir = r'D:\Hindcast_reader_tests\Schimsv5\WHOI_calvin\SCHISM_v5'
            output_file_base = 'Calvin Schim v5'
            file_mask = '*.nc'
            title= 'SCHISM_v5 calvin'
            x0 = [[-155, 20],
                  [-160, 21.5],
                  [-158, 20]
                  ]
            time_step = 15*60
            ax = None
            geo_cords=True

        case 142:
            #schism v5 auckland,
            root_input_dir = r'D:\Hindcast_reader_tests\Schimsv5\HaurakiGulfv5\01'
            output_file_base = 'SchismV5_test_Hauarki'
            file_mask = '*.nc'
            x0=[[-36.832885812299395, 174.76309434822716]]
            x0= np.flip(np.asarray(x0),axis=1)
            ax = None # Auck
            title = 'test schism v5 - Auck'
            time_step = 5 * 60
            geo_cords=True

        case 150:
            root_input_dir = r'D:\Hindcast_parts\pelorus2024'
            output_file_base = 'Pelourus_prelim'
            file_mask = 'pack2017*.nc'

            x0 = [[-41.26352277695916, 173.80657335148985],
                  [-41.07330690449923, 173.99402755852105],
                    ]
            x0=np.flip(np.asarray(x0),axis=1)
            ax=None# ax = [1727860, 1823449, 5878821, 5957660]  # Auck
            title= 'Pelourus prelim test'
            geo_cords=True


        case 152:
            root_input_dir = r'Z:\Hindcasts\NorthIsland\2024_hauraki_gulf_auck_uni\2020'
            output_file_base = 'test_Hauarki'
            file_mask = 'schout*.nc'
            x0 = [[-40.929089091498696, 173.88020093492983],
                  [-37.070731274878, 175.39302783837365],
                  [-36.4051733326401, 174.7771263023033],
                  [-36.85502113978176, 174.6807647189683]
                  ]
            x0 = np.flip(np.asarray(x0), axis=1)
            geo_cords=True
            ax = None # Auck
            title = 'test_ Hauarki'

        case 153:
            root_input_dir = r'Z:\Hindcasts\UpperSouthIsland\2024_pelorus_schism\downloaded\2017'
            output_file_base = 'test_pelorus'
            file_mask = 'Pel*.nc'

            x0 = [[-40.929089091498696, 173.88020093492983],
                  [-41.199976461262594, 173.9678480817815],
                  ]
            x0 = cord_transforms.WGS84_to_NZTM(np.flip(np.asarray(x0), axis=1)).tolist()
            ax = None  # Auck
            title = 'SCHISM pelorus'

        case 154:
            root_input_dir = r'D:\Hindcast_reader_tests\Schimsv5\Schism_CSIRO_all_Aust_chapps'
            output_file_base = 'CSIRO_chapps'
            file_mask = '*.nc'

            x0 = [[144.9197509621227,-39.25418444000394],
                  [  139.3017433775739,-14.572645655376444],
                  ]

            ax = None  # Auck
            title = 'CSIRO_chapps'
            params['time_buffer_size']=6
            is3D = False
            geo_cords=True

        case 200:
            # FVCOM
            root_input_dir=r'D:\Hindcast_reader_tests\FVCOM\LakeSuperior\historical_sample\2022'
            x0 = [[47.540046778478064, 360-87.64392022390314]]
            x0 = np.flip(np.asarray(x0), axis=1)
            file_mask = 'nos.lsofs.fields.n000*.nc'
            output_file_base = 'FVCOM_Lake_Superior'
            #reader ='oceantracker.reader.dev.dev_FVCOM_reader.FVCOM'
            max_days=30
            title = 'FVCOM test'
            geo_cords=True
        case 201:
            # FVCOM
            root_input_dir = r'D:\Hindcast_reader_tests\FVCOM\Dagens_Norway_Marcus'
            x0 = [315283,6542132]
            file_mask = 'FVCOM.nc'
            output_file_base = 'FVCOM_Dagens_Norway_Marcus'

            max_days = 30
            title = 'FVCOM_Dagens_Norway_Marcus'
            geo_cords = False
        case 202:
            # FVCOM
            root_input_dir = r'D:\Hindcast_reader_tests\FVCOM\Norway_example'
            x0 = [[610457.0167590725, 7776882.151875901],
                  [710311.4661038306, 7762934.682539682],
                  [657955.3494203629, 7745585.391414141]]
            file_mask = 'AkvaplanNiva_sample_lonlat_fixed.nc'
            output_file_base = 'AkvaplanNiva_sample_lonlat_fixed'

            max_days = 30
            title = 'FVCOM Norway test'
            geo_cords = False

        case 300:
            #ROMS test
            root_input_dir = r'D:\Hindcast_reader_tests\ROMS_samples'
            x0 = [[41.91527213998341, -70.33170368895726], # cape code
                 [44.78577529626732, -66.39180546827933],
                  [33.85502775199189, -73.47506471772721],
                  [37.01033167397936, -75.88494735794337],
                  ]

            x0 = np.flip(np.asarray(x0), axis=1)
            file_mask  =  'DopAnV2R3-ini2007_da_his.nc'
            output_file_base= 'ROMS'
            title = 'ROMS DopAnV2R3'
            show_grid = True
            geo_cords=True

        case    301:
            # ROMS test mid atlantic
            root_input_dir = r'D:\Hindcast_reader_tests\ROMS_samples\ROMS_Mid_Atlantic_Bight'
            x0 = [[41.91527213998341, -70.33170368895726],  # cape code
                  [44.78577529626732, -66.39180546827933],
                  [33.85502775199189, -73.47506471772721],
                  [37.01033167397936, -75.88494735794337],
                  [35.01033167397936, -75.88494735794337],
                  ]

            x0 = np.flip(np.asarray(x0), axis=1)
            file_mask = 'doppio_his_2017*.nc'
            output_file_base = 'ROMS_Mid_Atlantic_Bight'
            title = 'ROMS_Mid_Atlantic_Bight test'
            show_grid = True
            geo_cords = True

        case 302:
            #ROMS MOANA
            root_input_dir = r'D:\Hindcast_reader_tests\ROMS_samples\MOANA_project_National_hindcast\Hourly_nestfiles'
            x0 = [[-40.66135468498551, 173.30957722210422],
                  [-41.31961522893702, 174.44623376869356],
                  [-37.30768692090635, 176.81423536983425],
                  [-36.31378083617751, 173.397487934100873]
                  ]
            x0 = np.flip(np.asarray(x0),axis=1)
            file_mask  =  'nz5km_his*.nc'
            output_file_base= 'ROMS_moana'
            title = 'ROMS Moana'
            show_grid = True
            geo_cords = True
        case 400:
            # DELFT FM, fixed z
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\DELF3DFM-fix-z-silawasi'
            x0= [[-0.4876992148036644, 129.18935660697986],
                 [-2.788645108730445, 123.88768495956097]]
            x0 = np.flip(np.asarray(x0),axis=1)
            file_mask = 'NSulawesi_*.nc'
            output_file_base = 'DELF3D-FM-z-layer'
            title = 'DELF3D-FM test-z-layer'
            is3D = True
            geo_cords = True

        case 401:
            # DELFT FM exmouth
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\AIMS_Exmouth'

            x0=[[230372.0534805571, 7581341.601568772]]
            file_mask = 'Exmouth_FlowFM*.nc'
            output_file_base = 'DELF3D-FM_Exmouth'
            title = 'DELF3D-FM Exmouth'
            is3D = False
            show_grid = False
            time_step = 10 * 60
        case 402:
            # DELFT FM -sigma, wont work as only current speed in files
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\AIMS_FlowFM'

            x0=[[230372.0534805571, 7581341.601568772]]
            file_mask = 'FlowFM_map*.nc'
            output_file_base = 'DELF3D-FM-sigma'
            title = 'DELF3D-FM AIMS sigma'

            show_grid = True

        case 403:
            # DELFT FM AIMS_Uralia, wont work as pentagon cells
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\AIMS_Uralia'

            x0=[[230372.0534805571, 7581341.601568772]]
            file_mask = 'Uralia_FlowFM_map*.nc'
            output_file_base = 'DELF3D-FM_Uralia'
            title = 'DELF3D-FM AIMS_Uralia'
            #reader = 'oceantracker.reader.dev_delft_fm.DELFTFM'
            is3D = False
            show_grid = False
        case 404:
            # Grenvelingen
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\Grenvelingen'

            x0=[  [59584.69931634, 424424.59040316],
                  [57706., 421967.24984360463],
                    ]
            file_mask = 'Grevelingen-FM_*_map.nc'
            output_file_base = 'DELF3D-FM_Grevelingen'
            title = 'DELF3D-FM Grenvelingen'
            #reader = 'oceantracker.reader.dev_delft_fm.DELFTFM'
            is3D = True
            show_grid = True

        case 410:
            # circular  quay, sigma
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\DELFT3D-sigma-circularkey'

            x0= [[337172.6806029637, 6252142.38595879],
                 [339878.96782871, 6255122.768058079]]

            file_mask = 'CircQuay*_map.nc'
            output_file_base = 'CircQuay'
            title = 'DELFT3D CircQuay'
            #reader = 'oceantracker.reader.dev_delft_fm.DELFTFM'
            is3D = True
            show_grid = True

        case 411:
            # DELFT FM hananui, sigma
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\Deft3d-sigma-Stantech_hananui\Version_2'

            x0 = [[-46.76850063886385, 168.1665833416483],
                  [-46.6651360690957, 168.5548344059933],
                  [-46.948229184324596, 168.34936820699286]]
            x0 = np.flip(np.asarray(x0), axis=1)
            file_mask = 'D3*.nc'
            output_file_base = 'DELF3D-FM_hananui'
            title = 'DELF3D-FM_hananui'
            is3D = True
            show_grid = True
            time_step = 10 * 60
            geo_cords = True

        case 412:
            # DELFT 2D Perth_ashmore_reef_camille
            x0 = [[510630, 8639600]]

            output_file_base = 'Delft3D_Perth_ashmore_reef_camille'
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\DEFT3D-2D-ashmore_reef_camille'
            file_mask = 'FlowFM_map.nc'  # hydrodynamic file name

            title = 'Delft3D Perth_ashmore_reef_camille'
            is3D = False
            show_grid = True
            time_step = 10 * 60

        case 413:
            # AREM_perth, raphael mixed fixed z and sigma vert grid, LSC?
            root_input_dir = r'D:\Hindcast_reader_tests\Delft3D\AREM_perth_raphael'

            x0 = [[136.8448876148498, -34.437943839048],
                  [135.86483495818868, -36.55882205292946],
                  [138.07902799731195, -34.96816339251836],
                  [139.20427364014512, -36.12404201908376]]
            file_mask = 'AREM*.nc'
            output_file_base = 'Delft3D_AREM_perth_raphael'
            title = 'Delft3D_AREM_perth_raphael'
            is3D = True
            show_grid = True
            time_step = 10 * 60
            geo_cords = True

        case   1100:
            # batic sea GLORYS
            x0 = [ [58.36351222050503, 21.7318678553635],
                [55.54839701166633, 16.870008930959628],
                   ]
            x0= np.flip(np.asarray(x0), axis=1)
            # x0[:,0] += -90. + 360 # todo hack to get ross sea right acros date line in utm transform

            file_mask = '*.nc'
            output_file_base = 'GLORYS'
            title = 'GLORYS baltic test'
            root_input_dir = r'D:\Hindcast_reader_tests\Glorys\BalticSea'
            use_open_boundary = True
            max_days =10
            time_step = 1800.
            pulse_size = 10
            is3D =True
            geo_cords=True

        case   1101:
            # copernicus GLORYS
            root_input_dir = r'D:\Hindcast_reader_tests\Glorys\glorys_seasuprge3D'
            file_mask = 'cmems*.nc'

            x0 = [[174.665532083399, -35.922300421719214],  # hen and chickes, in outer grid
                  [167.70585302583135, -41.09760403942677],
                  [168.18486957886807, -41.126477553835635],
                  [178.78311081480544, -34.83205141270341],
                  [179.74114392087887, -35.81375090260477],
                  [178.9627420221942, -41.47295972674199]
                  ]

            output_file_base = 'GLORYS3D'
            title = 'GLORYS 3D seaspurge '
            use_open_boundary = True
            max_days =10
            time_step = 1800.
            pulse_size = 10
            is3D =True
            geo_cords = True

        case  1102:
            # copernicus GLORYS 2D, surface values

            root_input_dir = r'D:\Hindcast_reader_tests\Glorys\glorysRemySeaSpurgeSurfaceTestData2D'
            file_mask = '*.nc'

            x0 = [[174.665532083399, -35.922300421719214],  # hen and chickes, in outer grid
                  [167.70585302583135, -41.09760403942677],
                  [168.18486957886807, -41.126477553835635],
                  [178.78311081480544, -34.83205141270341],
                  [179.74114392087887, -35.81375090260477],
                  [178.9627420221942, -41.47295972674199]
                  ]

            output_file_base = 'GLORYS_seasurge2D'
            title = 'GLORYS 2D seaspurge test'
            use_open_boundary = True
            max_days = 10
            time_step = 1800.
            pulse_size = 10
            is3D = False
            geo_cords=True

        case 2000:
                # nested schism
                pulse_size = 5
                root_input_dir = r'Z:\Hindcasts\NZ_region\2024_OceanNumNZ-2022-06-20\final_version\2012\09'

                output_file_base = 'shared_reader'
                file_mask = 'NZfinite*.nc'
                max_days =5# 30
                use_open_boundary = True

                x0=[[-35.80822176918771, 174.43613622407605],# inside whargeri
                    [-35.87936265079254, 174.52205865417034], # harbour jet
                    [-35.94290227656262, 174.4761188861907],  # nearshore brembay
                    [-35.91960370397214, 174.59610759097396],
                    [-35.922300421719214, 174.665532083399],  # hen and chickes, in outer grid
                    [-35.922300421719214, 174.665532083399], # hen and chickes, in outer grid
                    ]
                x0 = np.flip(np.asarray(x0), axis=1)

                title = 'nested  NZ schism Whangarei'
                nested_readers= [dict(name='nest1',
                        input_dir = r'D:\Hindcasts\NorthIsland\2023WhangareiHarbour2012\schism_standard_variables\Existing_Sep2012_temp',
                        hgrid_file_name=r'D:\Hindcasts\NorthIsland\2023WhangareiHarbour2012\schism_standard_variables\hgrid.gr3',

                        file_mask = 'schout*.nc',
                        EPSG_code=2193 )]
                params['reader'].update(EPSG_code=2193)


        case 3000:
            root_input_dir = 'dummy_data_dir'
            file_mask = 'single_ocean_gyre2D.nc'
            output_file_base = 'dummy_data_single_ocean_grye'
            x0 = [[20000, 10000],
                   ]
            reader ='oceantracker.reader.dummy_data_reader.DummyDataReader'
            title ='Dummy test  bed'
        case _:

            return None, None

    params['release_groups'][0]['points'] = x0

    params['particle_statistics'] = [{ 'name' :'grid1','class_name': 'GriddedStats2D_timeBased',
                                       'release_group_centered_grids': True,
                                        'grid_span' : [.1,.15] if geo_cords else [10000,10000],
                                       'update_interval': 3600, 'particle_property_list': ['water_depth'],
                                       'status_list':['moving'], 'z_min': -2,
                                       'grid_size': [120, 121]},
                                     ]

    params.update(user_note=title,output_file_base=output_file_base,
                    max_run_duration= max_days*24*3600, time_step= time_step, use_open_boundary=use_open_boundary )
    params['reader'].update(input_dir=root_input_dir, regrid_z_to_sigma_levels = not args.nativez,
                            file_mask=file_mask,
                            ignore_time_gaps = True if n_case in [100,] else False, # these cae have issues
                            #hindcast_catalog_cache_file=  path.join(r'F:\temp\OTcache', title.replace(' ','_'))+'_cat.json' if args.cache else None,
                            class_name=reader)
    if water_depth_file is not None:
        params['reader']['water_depth_file'] = water_depth_file
        params['reader']['load_fields'] = ['water_depth']

    if params['reader']['class_name'] is  None:   del params['reader']['class_name']


    params['release_groups'][0].update(pulse_size=pulse_size)

    if is3D:
        params['velocity_modifiers'] = [
           {'name':'fall_vel',
              'class_name': 'oceantracker.velocity_modifiers.terminal_velocity.TerminalVelocity',
              'value': terminal_vertical_vel}]

    if hgrid_file is not None:
        params['reader']['hgrid_file_name']= hgrid_file

    params['time_step'] = time_step
    params['nested_readers']=nested_readers

    plot_opt=dict(ax=ax,show_grid=show_grid)
    return params, plot_opt


if __name__ == '__main__':

    parser = argparse.ArgumentParser()
    parser.add_argument('--test', default=None, type= int)
    parser.add_argument('--group', default=None, type=str)
    parser.add_argument('-all', action='store_true')
    parser.add_argument('-cache', action='store_true') # cache hidcast catalog

    parser.add_argument('-nativez', action='store_true')
    parser.add_argument('-gridplot', action='store_true')
    parser.add_argument('-plot', action='store_true')
    parser.add_argument('-skip_run', action='store_true')
    parser.add_argument('-debug_plots', action='store_true')
    parser.add_argument('-save_plot', action='store_true')
    args = parser.parse_args()

    root_output_dir = r'D:\OceanTrackerOutput\test_reader_formats'

    test_groups=dict( schism=[100,121,141,152,153,154],
                      ROMS=[300,301,302],
                      fvcom= [200, 201,202],
                        delft3d=[400,401,404,410,411,412,413],
                        glorys=[1101,1102])
    test_groups['all'] = [item for sublist in test_groups.values() for item in sublist]
    if args.test is None:
        tests =[100]
    else:
        tests=[args.test]
    if args.group:
        # run one group of tests
        tests= test_groups[args.group]
    if args.all:
        # run all tests
        tests = [item for key, sublist in test_groups.items() for item in sublist]

    tests= list(set(tests)) # make unique
    tests.sort()

    for n in tests:
        params, plot_opt= get_case(n, args)
        if params is None: continue
        params.update( root_output_dir = root_output_dir,
                    dev_debug_plots = args.debug_plots,
                    use_A_Z_profile = False,
                    debug=True,
                       display_grid_at_start=args.gridplot, #  use giput to get cords
                    #NUMBA_cache_code=True
                    #display_grid_at_start=True
                       )
        if len(tests) > 1:  params['max_run_duration'] = 24*3600 # limit 2 one day for mutlti tests
        if not args.skip_run:
            caseInfoFile= run(params)
            if caseInfoFile is None: raise(Exception(f'Test {n} has errors'))
        else:
            caseInfoFile= path.join(params['root_output_dir'],params['output_file_base'],
                                    params['output_file_base']+'_caseInfo.json')


        # do plot
        if args.plot and caseInfoFile is not None:
            track_data = load_output_files.load_track_data(caseInfoFile, gridID = 1 if len(params['nested_readers']) == 1 else 0)
            if False:
                plot_utilities.display_grid(track_data['grid'], ginput=3, axis_lims=None)
            plot_base = path.join(params['root_output_dir'],params['output_file_base'],params['output_file_base'])

            plot_file = plot_base + '_tracks_01.mp4' if args.save_plot else None

            plot_tracks.animate_particles(track_data, axis_lims=None, axis_labels=True,
                                          title=params['user_note'], movie_file=plot_file, aspect_ratio=None,
                                          show_grid=plot_opt['show_grid'])
            if track_data['x'].shape[1] > 2:
                plot_tracks.plot_path_in_vertical_section(track_data, particleID=0, )


            plot_file = plot_base + '_decay_01.mp4' if args.save_plot else None

            if len(params['nested_readers']) > 0:
                plot_tracks.animate_particles(track_data, axis_lims=plot_opt['ax'],
                                              title='Ross Sea',
                                              colour_using_data=track_data['hydro_model_gridID'],
                                              vmin =0, vmax=len(params['nested_readers'])+3,
                                              #part_color_map='hot_r',
                                              part_color_map='hot',
                                              #size_using_data=track_data['part_decay'],
                                              movie_file=plot_file,
                                              fps=24,
                                              aspect_ratio=None,
                                              interval=20, show_dry_cells=False)




