from scipy.spatial import cKDTree
import numpy as np

from oceantracker.shared_info import shared_info as si
from time import perf_counter
from oceantracker.util.timer_tree import timed
from oceantracker.util import numpy_util
from oceantracker.interpolator.util import triangle_interpolator_util,  find_initial_cell, triangle_walk


class FindHoriCellTriangleWalk(object):


    def __init__(self, grid, params):

        self.grid, self.params= grid, params
        self.info={}

        # tree for initial search
        self.KDtree = cKDTree(grid['x'])

        # pre calc matric to calculate bc coords
        t0= perf_counter()
        grid['bc_transform'] = triangle_interpolator_util.get_BC_transform_matrix(grid['x'].data, grid['triangles']).astype(np.float64)

        # build triangle walk array of structures
        self.tri_walk_AOS = numpy_util.numpy_array_of_structures_from_dict(
            dict(bc_transform= grid['bc_transform'],
                 adjacency=grid['adjacency'],
                 #   adjacency=grid['adjacency_with_dry_edges']
                 )
        )
        si.msg_logger.progress_marker('Built barycentric-transform matrix', start_time=t0,tabs=0)

        # classes need by this class
        si.add_class('particle_properties', name='n_cell', class_name='ManuallyUpdatedParticleProperty', write=False, dtype='int32',
                     initial_value=0, caller=self)  # start with cell number guess of zero
        si.add_class('particle_properties', name='n_cell_last_good', class_name='ManuallyUpdatedParticleProperty', write=False, dtype='int32',
                     initial_value=0, caller=self)
        si.add_class('particle_properties', name='need_fixingIDs', class_name='ManuallyUpdatedParticleProperty',
                     write=False, dtype='int32',
                     initial_value=0, caller=self)
        si.add_class('particle_properties', name='cell_search_status', class_name='ManuallyUpdatedParticleProperty', write=False,
                     initial_value=si.cell_search_status_flags.ok, dtype='int8', caller=self)

        si.add_class('particle_properties', name='bc_coords', class_name='ManuallyUpdatedParticleProperty', write=False,
                     initial_value=0., vector_dim=3, dtype='float32', caller=self)
        si.add_class('particle_properties', name='bc_coords_last_good', class_name='ManuallyUpdatedParticleProperty', write=False,
                     initial_value=0., vector_dim=3, dtype='float32', caller=self)
        info = self.info
        info['particles_walked'] = 0
        info['number_of_triangles_walked'] = 0


    @timed('Find initial horizontal cell')
    def find_initial_hori_cell(self, xq):
        # find cell containing xq, without a starting guess
        n_cell, bc, is_inside_domain= find_initial_cell.find_initial_cell(xq, self.grid, self.KDtree, self.tri_walk_AOS,
                                                                           self.params['bc_walk_tol'], self.params['max_search_steps'])
        return n_cell, bc, is_inside_domain

    def find_cell(self,xq, active):
        part_prop = si.class_roles.particle_properties
        grid= self.grid
        n_cell = part_prop['n_cell'].data
        bc_coords = part_prop['bc_coords'].data
        cell_search_status = part_prop['cell_search_status'].data

        params = self.params

        particles_walked, numb_walks = self.BCwalk(xq, self.tri_walk_AOS, grid['dry_cell_index'],
                                n_cell, cell_search_status, bc_coords,
                                params['max_search_steps'], params['bc_walk_tol'],
                                si.settings.block_dry_cells, active)

        return dict(particles_walked= particles_walked,numb_walks=numb_walks )

    def close(self):
        info= self.info
        # convert mapped array counts to int
        for key in info.keys():
            if isinstance(info[key], np.ndarray) and info[key].size == 1:
                info[key] = int(info[key])

    # walk is in its own module so find_initial_cell can also use it
    BCwalk = staticmethod(triangle_walk.BCwalk)
