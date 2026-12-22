import numpy as np
from oceantracker.interpolator.util.triangle_interpolator_util import check_if_point_inside_triangle_connected_to_node
from oceantracker.interpolator.util.triangle_walk import BCwalk, search_ok


def find_initial_cell(xq, grid, KDtree, tri_walk_AOS, bc_walk_tol, max_walk_steps, n_retry_nodes=16):
    # find the triangle containing each point xq, without a starting guess
    # returns n_cell, bc and is_inside_domain, with n_cell = -1, bc = 0 and is_inside_domain = False if not found
    # 1) KD tree gives the nearest node
    # 2) test the triangles attached to that node
    # 3) if not in any of them, triangle walk from the closest of them,
    #    as the containing triangle need not have the nearest node as a corner, eg skinny triangles
    # 4) a walk can stop at a concave domain boundary, eg when the nearest node is across a strip of land,
    #    so repeat 2) and 3) for the next n_retry_nodes nearest nodes, until found
    x = np.ascontiguousarray(xq[:, :2], dtype=np.float64)
    N = x.shape[0]
    n_cell = np.full((N,), -1, dtype=np.int32)
    bc = np.zeros((N, 3), dtype=np.float64)
    is_inside_domain = np.full((N,), False)

    sel = np.flatnonzero(np.all(np.isfinite(x), axis=1))  # KD tree rejects non-finite coords, these are not found
    if sel.size == 0: return n_cell, bc, is_inside_domain

    # nearest node
    nodes = KDtree.query(x[sel, :])[1].astype(np.int32)
    found = _search_from_nodes(x, sel, nodes, grid, tri_walk_AOS, bc_walk_tol, max_walk_steps, n_cell, bc, is_inside_domain)
    sel = sel[~found]

    # retry from the next nearest nodes
    k = min(n_retry_nodes + 1, KDtree.n)
    if sel.size > 0 and k > 1:
        nodes = KDtree.query(x[sel, :], k=k)[1][:, 1:].astype(np.int32)  # nearest node already tried
        for j in range(nodes.shape[1]):
            found = _search_from_nodes(x, sel, nodes[:, j], grid, tri_walk_AOS, bc_walk_tol, max_walk_steps, n_cell, bc, is_inside_domain)
            sel, nodes = sel[~found], nodes[~found, :]
            if sel.size == 0: break

    return n_cell, bc, is_inside_domain


def _search_from_nodes(x, sel, nodes, grid, tri_walk_AOS, bc_walk_tol, max_walk_steps, n_cell, bc, is_inside_domain):
    # search for the triangle containing x[sel], starting from nodes, steps 2) and 3) above
    # fills n_cell, bc, is_inside_domain at sel where found, returns which of sel were found
    found, n_cell_sel, bc_sel, closest_tri = check_if_point_inside_triangle_connected_to_node(x[sel, :], nodes,
                                    grid['node_to_tri_map'], grid['tri_per_node'], grid['bc_transform'], bc_walk_tol)

    walk = np.flatnonzero(~found & (closest_tri >= 0))
    if walk.size > 0:
        walk_n_cell = closest_tri[walk]  # start triangles, replaced by found triangles
        walk_bc = np.zeros((walk.size, 3), dtype=np.float64)
        walk_status = np.zeros((walk.size,), dtype=np.int8)
        BCwalk(x[sel[walk], :], tri_walk_AOS, np.zeros((0,), dtype=np.uint8),  # dry cells are not blocked
               walk_n_cell, walk_status, walk_bc, max_walk_steps, bc_walk_tol, False,
               np.arange(walk.size, dtype=np.int32))
        ok = walk_status == search_ok
        found[walk[ok]] = True
        n_cell_sel[walk[ok]] = walk_n_cell[ok]
        bc_sel[walk[ok], :] = walk_bc[ok, :]

    n_cell[sel[found]] = n_cell_sel[found]
    bc[sel[found], :] = bc_sel[found, :]
    is_inside_domain[sel[found]] = True
    return found
