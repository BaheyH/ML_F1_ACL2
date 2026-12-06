"""Additional Member 1 edge tests against graph-scoped M1 raw CSVs."""
import unittest
from milestone3.member1.pipeline import Member1Pipeline

class IntegrationEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = Member1Pipeline('rule')

    def test_circuit_fact_from_dated_grand_prix(self):
        result = self.parser.parse('Where is the 2019 German Grand Prix circuit located?')
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['entities']['circuit_id'], 10)

    def test_circuit_fact_multiple_historical_venues_clarifies(self):
        result = self.parser.parse('Where is the Canadian Grand Prix circuit located?')
        self.assertEqual(result['status'], 'clarify_entities')
        self.assertTrue(result['ambiguous'])
        self.assertEqual(result['ambiguous'][0]['type'],'circuit')

    def test_constructor_alias(self):
        result = self.parser.parse('How many GP points did mercedes amg score in 2022?')
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(result['entities']['constructor_id'], 131)

    def test_race_year_not_in_dataset_does_not_invent_id(self):
        result = self.parser.parse('Who won the 2020 German Grand Prix?')
        self.assertNotEqual(result['status'], 'ready')
        self.assertNotIn('race_id', result['entities'])

    def test_newer_raw_race_outside_graph_scope_does_not_invent_id(self):
        result = self.parser.parse('Who won the 2025 Australian Grand Prix?')
        self.assertNotEqual(result['status'], 'ready')
        self.assertNotIn('race_id', result['entities'])

    def test_followup_replaces_only_year(self):
        first = self.parser.parse('How many podiums did Lewis Hamilton get in 2021?')
        second = self.parser.parse('And in 2020?', {'intent':first['intent'],
                       'metric': first['metric'], 'entities': first['entities']})
        self.assertEqual(second['status'],'ready')
        self.assertEqual(second['entities']['driver_id'],1)
        self.assertEqual(second['entities']['year'],2020)

    def test_out_of_scope_preserves_cache(self):
        first = self.parser.parse('How many podiums did Lewis Hamilton get in 2021?')
        second = self.parser.parse('What is the weather tomorrow?', {
            'intent':first['intent'], 'metric':first['metric'], 'entities':first['entities']})
        self.assertEqual(second['status'],'out_of_scope')
        self.assertEqual(second['entities']['driver_id'],1)

if __name__ == '__main__':unittest.main()
