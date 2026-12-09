"""The concrete classes must extend the original base classes and override every method."""

import inspect
import unittest

from implementations import ProjectBoardImpl, TeamImpl, UserImpl
from project_board_base import ProjectBoardBase
from team_base import TeamBase
from user_base import UserBase

PAIRS = [(UserImpl, UserBase, 5), (TeamImpl, TeamBase, 7), (ProjectBoardImpl, ProjectBoardBase, 6)]


class ContractTests(unittest.TestCase):
    def test_subclassing_and_full_override_with_same_signatures(self):
        total = 0
        for impl, base, expected in PAIRS:
            self.assertTrue(issubclass(impl, base))
            names = [n for n, f in inspect.getmembers(base, inspect.isfunction) if not n.startswith("_")]
            self.assertEqual(len(names), expected, base.__name__)
            for name in names:
                self.assertIn(name, vars(impl), f"{impl.__name__}.{name} not overridden")
                base_params = list(inspect.signature(getattr(base, name)).parameters)
                impl_params = list(inspect.signature(getattr(impl, name)).parameters)
                self.assertEqual(base_params, impl_params, f"signature of {name}")
            total += len(names)
        self.assertEqual(total, 18)
