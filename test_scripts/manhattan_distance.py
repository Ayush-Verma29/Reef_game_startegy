import math

def manhattan_distance(point1, point2):
    """
    Calculate the Manhattan distance between two points in N-dimensional space.
    
    Args:
        point1 (list/tuple): Coordinates of the first point.
        point2 (list/tuple): Coordinates of the second point.
    
    Returns:
        float: Manhattan distance.
    
    Raises:
        ValueError: If points are not the same dimension.
        TypeError: If inputs are not lists/tuples of numbers.
    """
    # Validate input types
    if not (isinstance(point1, (list, tuple)) and isinstance(point2, (list, tuple))):
        raise TypeError("Points must be lists or tuples of numbers.")
    
    if len(point1) != len(point2):
        raise ValueError("Points must have the same number of dimensions.")
    
    # Ensure all elements are numbers
    if not all(isinstance(x, (int, float)) for x in point1 + point2):
        raise TypeError("All coordinates must be integers or floats.")
    
    return sum(abs(a - b) for a, b in zip(point1, point2))


# ------------------ TEST SCRIPT ------------------
import unittest

class TestManhattanDistance(unittest.TestCase):
    def test_2d_points(self):
        self.assertEqual(manhattan_distance((1, 2), (4, 6)), 7)
    
    def test_3d_points(self):
        self.assertEqual(manhattan_distance([1, 2, 3], [4, 0, 6]), 8)
    
    def test_same_point(self):
        self.assertEqual(manhattan_distance((0, 0), (0, 0)), 0)
    
    def test_negative_coordinates(self):
        self.assertEqual(manhattan_distance((-1, -2), (3, 4)), 10)
    
    def test_invalid_dimension(self):
        with self.assertRaises(ValueError):
            manhattan_distance((1, 2), (1, 2, 3))
    
    def test_invalid_type(self):
        with self.assertRaises(TypeError):
            manhattan_distance("abc", (1, 2))

if __name__ == "__main__":
    unittest.main()
