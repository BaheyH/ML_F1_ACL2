import unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from milestone3.member1.intent_specs import LABELS, GRAPH_LABELS
from milestone3.member1.entities import F1Entities
from milestone3.member1.pipeline import Member1Pipeline
from milestone3.member1.rule_classifier import classify, detect_metric

class MemberOneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pipeline=Member1Pipeline('rule')
        cls.entities=F1Entities()

    def test_intent_count(self):
        self.assertEqual(len(GRAPH_LABELS),10)
        self.assertEqual(len(LABELS),12)

    def test_real_csv_rows(self):
        self.assertEqual(len(self.entities.drivers),861)
        self.assertEqual(len(self.entities.races),1125)

    def test_full_driver_name_resolves(self):
        result=self.pipeline.parse('How many podiums did Lewis Hamilton get in 2021?')
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['entities']['driver_id'],1)
        self.assertEqual(result['metric'],'podiums')

    def test_surname_ambiguity_not_guessed(self):
        r=self.pipeline.parse('How many points did Schumacher score in 2000?')
        self.assertEqual(r['status'],'clarify_entities')
        self.assertTrue(any(a['type']=='driver' for a in r['ambiguous']))

    def test_follow_up_retains_driver(self):
        r=self.pipeline.parse('How many podiums did Lewis Hamilton get in 2021?')
        follow=self.pipeline.parse('And in 2020?',{'intent':r['intent'],'metric':r['metric'],'entities':r['entities']})
        self.assertEqual(follow['entities']['driver_id'],1)
        self.assertEqual(follow['entities']['year'],2020)
        self.assertEqual(follow['status'],'ready')

    def test_singular_win_uses_cached_season_and_changes_metric(self):
        previous={'intent':'driver_season_performance','metric':'podiums',
                  'entities':{'driver_id':1,'year':2020}}
        result=self.pipeline.parse('How many races did Lewis Hamilton win?',previous)
        self.assertEqual(result['status'],'ready')
        self.assertEqual(result['intent'],'driver_season_performance')
        self.assertEqual(result['metric'],'wins')
        self.assertEqual(result['entities'],{'driver_id':1,'year':2020})

        without_cache=self.pipeline.parse('How many races did Lewis Hamilton win?')
        self.assertEqual(without_cache['status'],'clarify_entities')
        self.assertIn('year',without_cache['missing'])

        race_winner=self.pipeline.parse('Who won the 2019 German Grand Prix?')
        self.assertEqual(race_winner['intent'],'race_results')

    def test_out_of_scope_does_not_clear_entities(self):
        r=self.pipeline.parse('How many podiums did Lewis Hamilton get in 2021?')
        follow=self.pipeline.parse('What is the weather tomorrow?',{'intent':r['intent'],'metric':r['metric'],'entities':r['entities']})
        self.assertEqual(follow['status'],'out_of_scope')
        self.assertEqual(follow['entities']['driver_id'],1)

    def test_ambiguous_race_year(self):
        r=self.pipeline.parse('Who won the Monaco Grand Prix?')
        self.assertEqual(r['status'],'clarify_entities')
        self.assertTrue(any(a['type']=='race' for a in r['ambiguous']))

    def test_race_lookup(self):
        r=self.pipeline.parse('Who won the 2019 German Grand Prix?')
        self.assertEqual(r['status'],'ready')
        self.assertEqual(r['entities']['race_id'],1020)

    def test_prediction_routing(self):
        r=self.pipeline.parse('Predict Lewis Hamilton at the 2024 Monaco Grand Prix.')
        self.assertEqual(r['status'],'prediction_view')

    def test_multiple_drivers(self):
        r=self.pipeline.parse('Compare Lewis Hamilton versus Valtteri Bottas in 2021.')
        self.assertEqual(r['intent'],'head_to_head')
        self.assertEqual(r['entities']['driver_a_id'],1)
        self.assertEqual(r['entities']['driver_b_id'],822)

    def test_hybrid_explicit_and_fallback(self):
        from milestone3.member1.pipeline import hybrid_classify
        class FakeNeural:
            def classify(self, message, previous_intent=None):
                return {'intent': 'race_results', 'confidence': 0.75,
                        'reason': 'semantic similarity'}
        result = hybrid_classify('Predict Norris at Monaco.', neural=FakeNeural())
        self.assertEqual(result['intent'], 'podium_prediction')
        self.assertEqual(result['method'], 'hybrid:explicit_rule')
        result = hybrid_classify('Who took the chequered flag?', neural=FakeNeural())
        self.assertEqual(result['intent'], 'race_results')
        self.assertEqual(result['method'], 'hybrid:embedding')

    def test_hybrid_out_of_scope_and_cache(self):
        from milestone3.member1.pipeline import hybrid_classify
        self.assertEqual(hybrid_classify('What is the weather tomorrow?')['intent'], 'out_of_scope')
        cached = hybrid_classify('And in 2020?', 'driver_season_performance')
        self.assertEqual(cached['intent'], 'driver_season_performance')

    def test_metric_routing(self):
        self.assertEqual(detect_metric('grid_position_gains','Who gained the most positions from the grid?'),'largest_gain')
        self.assertEqual(detect_metric('qualifying_performance','Who qualified first?'),'pole')

if __name__=='__main__':unittest.main()
