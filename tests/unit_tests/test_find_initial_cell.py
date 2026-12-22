import numpy as np
import pytest
from scipy.spatial import cKDTree, Delaunay

from oceantracker.interpolator.util.find_initial_cell import find_initial_cell
from oceantracker.interpolator.util.triangle_interpolator_util import get_BC_transform_matrix
from oceantracker.util import triangle_utilities, numpy_util

bc_walk_tol = 1.0e-3  # interpolator defaults
max_search_steps = 500


def _make_grid(x, tri):
    x = np.asarray(x, dtype=np.float64)
    tri = np.asarray(tri, dtype=np.int32)
    node_to_tri_map, tri_per_node = triangle_utilities.build_node_to_triangle_map(tri, x)
    grid = dict(x=x, triangles=tri, node_to_tri_map=node_to_tri_map, tri_per_node=tri_per_node,
                adjacency=triangle_utilities.build_adjacency_from_node_tri_map(node_to_tri_map, tri_per_node, tri),
                bc_transform=get_BC_transform_matrix(x, tri).astype(np.float64))
    # as built by FindHoriCellTriangleWalk
    grid['tri_walk_AOS'] = numpy_util.numpy_array_of_structures_from_dict(
                                dict(bc_transform=grid['bc_transform'], adjacency=grid['adjacency']))
    return grid, cKDTree(x)


def _find(xq, grid, KDtree, **kwargs):
    return find_initial_cell(np.asarray(xq, dtype=np.float64), grid, KDtree, grid['tri_walk_AOS'],
                             bc_walk_tol, max_search_steps, **kwargs)


def _nearest_node_fan_only(xq, grid, KDtree):
    # the search before the fix: only the triangles attached to the nearest node
    _, nodes = KDtree.query(xq)
    return np.array([any(_is_inside(p, grid, t) for t in grid['node_to_tri_map'][n, :grid['tri_per_node'][n]])
                     for p, n in zip(xq, nodes)])


def _is_inside(p, grid, n_tri):
    T = grid['bc_transform'][n_tri]
    b = T[:2, :] @ (p - T[2, :])
    b = np.append(b, 1. - b.sum())
    return b.min() > -bc_walk_tol and b.max() < 1. + bc_walk_tol


def _check_found(xq, expected_tri, grid, KDtree, **kwargs):
    n_cell, bc, is_inside = _find(xq, grid, KDtree, **kwargs)
    assert np.all(is_inside)
    if expected_tri is not None:
        assert np.array_equal(n_cell, expected_tri)
    # bc must belong to the returned triangle and put the point inside it, to within the walk tolerance
    assert np.all(bc > -bc_walk_tol) and np.all(bc < 1. + bc_walk_tol)
    x_from_bc = np.einsum('nj,njd->nd', bc, grid['x'][grid['triangles'][n_cell]])
    assert np.allclose(x_from_bc, xq, rtol=0, atol=1e-10)
    return n_cell, bc


def test_point_whose_nearest_node_is_not_a_corner_of_its_triangle():
    # node 3 sits just below the base of triangle 0, so it is nearest to the point,
    # but only triangle 1 is attached to it
    x = [[0., 0.], [10., 0.], [5., 10.], [5., -1.]]
    tri = [[0, 1, 2], [0, 3, 1]]
    grid, KDtree = _make_grid(x, tri)
    xq = np.array([[5., 0.5]])

    assert KDtree.query(xq)[1][0] == 3
    assert not _nearest_node_fan_only(xq, grid, KDtree)[0]  # the old search misses it

    _check_found(xq, [0], grid, KDtree)


def test_walk_blocked_by_concave_boundary_is_retried_from_other_nodes():
    # U shaped domain: point in right arm, nearest nodes on the left arm across a land gap,
    # so walking from them hits the domain boundary
    x = [[0., -1.], [1., -1.], [1.2, -1.], [2.2, -1.],
         [0., 0.], [1., 0.], [1.2, 0.], [2.2, 0.],
         [0., 5.], [1., 5.],
         [0., 10.], [1., 10.], [1.2, 10.], [2.2, 10.]]
    tri = [[0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6],  # bottom
           [4, 5, 9], [4, 9, 8], [8, 9, 11], [8, 11, 10],  # left arm
           [6, 7, 13], [6, 13, 12]]  # right arm
    grid, KDtree = _make_grid(x, tri)
    xq = np.array([[1.25, 5.]])
    assert KDtree.query(xq)[1][0] == 9

    # walk from the nearest node alone is not enough
    n_cell, bc, is_inside = _find(xq, grid, KDtree, n_retry_nodes=0)
    assert not is_inside[0] and n_cell[0] == -1

    _check_found(xq, [11], grid, KDtree)


def test_points_outside_domain_and_bad_coords_not_found():
    x = [[0., 0.], [10., 0.], [5., 10.], [5., -1.]]
    tri = [[0, 1, 2], [0, 3, 1]]
    grid, KDtree = _make_grid(x, tri)
    xq = np.array([[20., 5.], [-3., -3.], [np.nan, 1.], [np.inf, np.inf], [5., 1.]])
    n_cell, bc, is_inside = _find(xq, grid, KDtree)
    assert np.array_equal(is_inside, [False, False, False, False, True])
    assert np.array_equal(n_cell, [-1, -1, -1, -1, 0])
    assert np.all(bc[:4] == 0.)


def test_venice_release_point_node_0035():
    # regression: eDNA release point rejected as outside the domain on the SHYFEM Venice lagoon grid.
    # Sub-mesh of grid triangle 31417 (nodes 9068, 9683, 9067) and the triangles attached to node 9069,
    # the point's nearest node, which is not a corner of 31417.
    x = [[12.237139701843262, 45.29381561279297],  # 8472
         [12.245409965515137, 45.29298782348633],  # 8695
         [12.24553108215332, 45.299163818359375],  # 9067
         [12.242074966430664, 45.29621887207031],  # 9068
         [12.245612144470215, 45.29341506958008],  # 9069
         [12.252373695373535, 45.29225540161133],  # 9070
         [12.249167442321777, 45.29541778564453],  # 9683
         [12.252653121948242, 45.29296875]]  # 9684
    tri = [[1, 4, 0], [5, 7, 4], [5, 4, 1], [0, 4, 3], [4, 7, 6], [4, 6, 3],
           [3, 6, 2]]  # last is grid triangle 31417
    grid, KDtree = _make_grid(x, tri)
    xq = np.array([[12.24560160470568, 45.29611814804199],  # node_0035, failed
                   [12.247035698984256, 45.29604878704416]])  # node_0085, ran

    assert np.array_equal(KDtree.query(xq)[1], [4, 6])
    assert np.array_equal(_nearest_node_fan_only(xq, grid, KDtree), [False, True])

    _check_found(xq, [6, 6], grid, KDtree)


@pytest.mark.parametrize('seed', [0, 1])
def test_random_points_inside_skinny_triangles_all_found(seed):
    # anisotropic Delaunay mesh -> many skinny triangles
    rng = np.random.default_rng(seed)
    x = rng.uniform(0., 1., size=(2000, 2)) * [1., 0.05]
    tri = Delaunay(x).simplices
    grid, KDtree = _make_grid(x, tri)

    n_per_tri = 5
    w = rng.dirichlet(np.ones(3), size=(tri.shape[0], n_per_tri))
    w = 0.01 + w * (1. - 3 * 0.01)  # strictly inside
    xq = np.einsum('tkj,tjd->tkd', w, grid['x'][tri]).reshape(-1, 2)
    expected = np.repeat(np.arange(tri.shape[0]), n_per_tri)

    assert not np.all(_nearest_node_fan_only(xq[:2000], grid, KDtree))  # the old search misses some

    n_cell, bc = _check_found(xq, None, grid, KDtree)
    # a point may lie within bc_walk_tol of a much larger neighbour and be given that triangle, but only rarely
    assert np.count_nonzero(n_cell != expected) < 5e-3 * xq.shape[0]
