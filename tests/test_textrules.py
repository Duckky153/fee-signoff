"""The number forms of funds/WRITING-RULES.md 1.4, the key words of 1.3 and the quote rule, on fixed sentences."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'servers' / 'calc'))
import textrules as T


class NumberForms(unittest.TestCase):
    def test_rates(self):
        for s in ['the fee is 2.25% of its Commitment', 'the fee is 2.25 percent of its Commitment',
                  'two and one-quarter percent (2.25%) of its Commitment']:
            self.assertEqual(T.parse_rates(s), {'2.25'}, s)
        self.assertEqual(T.parse_rates('a rate of 1.75% a year'), {'1.75'})
        self.assertEqual(T.parse_rates('Section 8.25 says'), set())

    def test_cuts(self):
        for s in ['reduced by 0.15 percentage point', 'reduced by 0.15 percentage points', 'reduced by 15 basis points',
                  'reduced by fifteen basis points (0.15 percentage point)']:
            self.assertEqual(T.parse_cuts(s), {'0.15'}, s)
        self.assertEqual(T.parse_cuts('reduced by 0.25 percentage point'), {'0.25'})
        self.assertEqual(T.parse_cuts('reduced by 50 basis points'), {'0.50'})

    def test_periods(self):
        for n, word in [(3, 'third'), (4, 'fourth'), (5, 'fifth')]:
            self.assertEqual(T.parse_periods(f'the day before its {word} anniversary'), {n})
        self.assertEqual(T.parse_periods('the day before its 3rd anniversary'), {3})
        self.assertEqual(T.parse_periods('a period of three (3) years ending the day before'), {3})
        self.assertEqual(T.parse_periods('a period of five (5) years'), {5})
        self.assertEqual(T.parse_periods('a period of three (4) years'), set())

    def test_dates(self):
        self.assertEqual(T.parse_dates('means August 10, 2023.'), {'2023-08-10'})
        self.assertEqual(T.parse_dates('means 10 August 2023.'), {'2023-08-10'})
        self.assertEqual(T.parse_dates('means February 15, 2022'), {'2022-02-15'})


A = {
    'first_close_date': '"First Closing Date" means February 15, 2022, the date of the first closing.',
    'investment_period': '"Investment Period" means the First Closing Date through the day before its fourth anniversary.',
    'rate_in_period': "Each Fee Partner's yearly fee is 2.00% of its Commitment.",
    'rate_after_period': "Each Fee Partner's yearly fee is 1.50% of its share of Held Cost.",
    'held_cost_share': 'Its share is its Commitment divided by the total Commitments of all Partners, the GP Partner included.',
    'held_cost_measured': 'Held Cost is measured at the end of the previous Fee Quarter.',
    'held_cost_moves': 'Only a sale (by the recorded cost of the part sold), a write-off (by its remaining cost) or a purchase (by its cost) changes Held Cost.',
    'full_quarter': "A full Fee Quarter's fee is one quarter of the yearly fee.",
    'part_quarter': 'A part of a Fee Quarter pays the full-quarter fee times the days in that part, divided by the days in that calendar quarter, counting the first and last day.',
    'billing': "Each Fee Quarter's fee is charged in advance on its first day.",
    'rounding': "Each Fee Partner's fee for a Fee Quarter is worked out exactly, then rounded once to the nearest cent, half a cent up.",
    'fee_free': 'The GP Partner pays no fee under this Section.',
    'side_letters': 'For the investor, each yearly rate in Sections 8.2 and 8.3 is reduced by 0.25 percentage point.',
    'later_close': 'A Fee Partner admitted after the First Closing Date pays on its admission day, without interest, the fees it would have paid from the First Closing Date through the Fee Quarter of its admission, as if admitted on the First Closing Date.',
}


class KeyWords(unittest.TestCase):
    def test_every_field_on_a_good_sentence(self):
        for field, s in A.items():
            self.assertTrue(T.groups_match(s, field), field)

    def test_values(self):
        self.assertTrue(T.value_in_quote('first_close_date', '2022-02-15', A['first_close_date'])[0])
        self.assertFalse(T.value_in_quote('first_close_date', '2022-02-16', A['first_close_date'])[0])
        self.assertTrue(T.value_in_quote('investment_period', {'years_after_first_close': 4}, A['investment_period'])[0])
        self.assertFalse(T.value_in_quote('investment_period', {'years_after_first_close': 5}, A['investment_period'])[0])
        self.assertTrue(T.value_in_quote('rate_in_period', '2.00', A['rate_in_period'])[0])
        self.assertFalse(T.value_in_quote('rate_in_period', '1.50', A['rate_after_period'])[0])  # wrong sentence: no commitment
        self.assertTrue(T.value_in_quote('side_letters', [{'partner_id': 'P11', 'cut_points': '0.25'}], A['side_letters'])[0])
        self.assertFalse(T.value_in_quote('side_letters', [{'partner_id': 'P11', 'cut_points': '0.20'}], A['side_letters'])[0])

    def test_missing_words_fail(self):
        self.assertFalse(T.groups_match('Held Cost is measured quarterly.', 'held_cost_measured'))
        self.assertFalse(T.groups_match('A sale or a purchase changes Held Cost.', 'held_cost_moves'))


class Quotes(unittest.TestCase):
    CLAUSE = ('(e) "Held Cost" means, at the end of a day, the cost recorded in the Fund’s books for the investments '
              'the Fund then holds. Only a sale, a write-off or a purchase changes it.')

    def test_word_for_word_within_one_sentence(self):
        self.assertTrue(T.quote_in_clause('the cost recorded in the Fund\'s  books', self.CLAUSE))
        self.assertTrue(T.quote_in_clause('Only a sale, a write-off or a purchase changes it.', self.CLAUSE))

    def test_spelling_case_and_two_sentences_fail(self):
        self.assertFalse(T.quote_in_clause('the cost recorded in the funds books', self.CLAUSE))
        self.assertFalse(T.quote_in_clause('the Fund then holds. Only a sale', self.CLAUSE))
        self.assertFalse(T.quote_in_clause('Held', self.CLAUSE))

    def test_abbreviations_do_not_split(self):
        s = T.sentences('Sample Ventures Fund I, L.P. pays no fee. The GP Partner pays no fee.')
        self.assertEqual(len(s), 2)


if __name__ == '__main__':
    unittest.main()
