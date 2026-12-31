import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError

from microforge.recipes import Recipes
from microforge.strategies import PROFILES, STRATEGIES, Strategy, resolve


class StrategyProfileTests(unittest.TestCase):
    def test_decoder_constraint_changes_only_the_declared_constraint(self):
        ordinary = vars(resolve('structured-edit'))
        constrained = vars(resolve('constrained-edit'))
        changed = {name for name in ordinary if ordinary[name] != constrained[name]}
        self.assertEqual(changed, {'name', 'purpose', 'constrained'})
        self.assertTrue(resolve('structured-edit').retains_edits)
        self.assertFalse(resolve('structured-edit').adaptive)

    def test_invalid_combinations_and_mutation_are_rejected(self):
        with self.assertRaises(ValueError):
            Strategy('invalid', 'invalid', constrained=True)
        with self.assertRaises(ValueError):
            Strategy('invalid', 'invalid', declarative=True)
        with self.assertRaises(FrozenInstanceError):
            resolve('baseline').editor = 'json'
        with self.assertRaises(TypeError):
            PROFILES['new'] = resolve('baseline')

    def test_recipe_power_is_separate_from_edit_addressing(self):
        task = 'Use subprocess for git operations and make the JSON journal atomic with os.replace'
        self.assertTrue(Recipes.for_task(resolve('declarative'), task).git)
        self.assertTrue(Recipes.for_task(resolve('adaptive'), task).atomic)
        self.assertFalse(any(vars(Recipes.for_task(resolve('symbols'), task)).values()))
        self.assertFalse(any(vars(Recipes.for_task(resolve('constrained-edit'), task)).values()))

    def test_profiles_are_available_without_a_task_or_model(self):
        result = subprocess.run([sys.executable, '-m', 'microforge', '--list-strategies'], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split()[0] for line in result.stdout.splitlines()], list(STRATEGIES))
