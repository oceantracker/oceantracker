import numpy as np
from oceantracker.shared_info import shared_info as si
from oceantracker.util.numba_util import njitOTparallel, prange
from oceantracker.interpolator.util.triangle_interpolator_util import _get_single_BC_cord_numba

# barycentric triangle walk, used to find particles' cells each time step, and by find_initial_cell

# integer versions of flags for numba
csf = si.cell_search_status_flags
search_ok = int(csf.ok)
search_bad_coord = int(csf.bad_coord)
search_failed = int(csf.failed)
search_hit_domain_boundary = int(csf.hit_domain_boundary)
search_hit_dry_cell = int(csf.hit_dry_cell)
search_hit_open_boundary = int(csf.hit_open_boundary)
open_bounday_edge = int(si.edge_types.open_boundary)

@njitOTparallel
def BCwalk(xq, tri_walk_AOS, dry_cell_index,
           n_cell, cell_search_status, bc_coords,
           max_triangle_walk_steps, bc_walk_tol, block_dry_cells,
           active):
    # Barycentric walk across triangles to find cells

    particles_walked = 0
    numb_walks = 0

    # loop over active particles in place
    for nn in prange(active.size):
        n = active[nn]
        particles_walked +=1
        bc = bc_coords[n, :]
        cell_search_status[n] = search_ok
        if np.isnan(xq[n, 0]) or np.isnan(xq[n, 1]):
            # if any is nan copy all and move on
            cell_search_status[n] = search_bad_coord
            continue

        n_tri = n_cell[n]  # starting triangle
        # do BC walk
        n_steps = 0

        while n_steps < max_triangle_walk_steps:
            # update barcentric cords of xq
            n_min, n_max = _get_single_BC_cord_numba(xq[n, :], tri_walk_AOS[n_tri]['bc_transform'], bc)

            if bc[n_min] > -bc_walk_tol and bc[n_max] < 1. + bc_walk_tol:
                # are now inside triangle, leave particle status as is
                break  # with current n_tri as found cell
            numb_walks += 1
            n_steps += 1
            # move to neighbour triangle at face with smallest bc then test bc cord again
            next_tri = tri_walk_AOS[n_tri]['adjacency'][n_min]  # n_min is the face num in  tri to move across

            if next_tri < 0:
                # if no new adjacent triangle, then are trying to exit domain at a boundary triangle,
                # keep n_cell, bc  unchanged
                if next_tri == open_bounday_edge:  # outside domain
                    # leave x, bc, cell, location  unchanged as outside
                    cell_search_status[n] = search_hit_open_boundary
                    break
                else:  # n_tri == -1 outside domain and any future
                    # solid boundary, so just move back
                    cell_search_status[n] = search_hit_domain_boundary
                    break

            # check for dry cell
            if block_dry_cells:  # is faster split into 2 ifs, not sure why
                if dry_cell_index[next_tri] > 128:
                    # treats dry cell like a lateral boundary,  move back and keep triangle the same
                    cell_search_status[n] = search_hit_dry_cell
                    break

            n_tri = next_tri

        # not found in given number of search steps
        if n_steps >= max_triangle_walk_steps:  # dont update cell
            cell_search_status[n] = search_failed

        if cell_search_status[n] == search_ok:
            # update cell anc BC for new triangle, if not fixed in solver after full step
            n_cell[n] = n_tri



    return particles_walked, numb_walks
