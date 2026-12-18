"""Offline checks from the project folder: python3 -B -m unittest discover -s optional"""
import unittest
import board
import ranking
from collector.feeds import normalize


class RankingTests(unittest.TestCase):
    def setUp(self):
        self.profile = board.profile(dict(roles=['Marketing Manager'], skills=['marketing'],
            home_terms=['UK', 'Europe'], minimum_annual=90000, minimum_gig_hourly=65,
            allow_location_pitches=False, unpriced_jobs='include', remote_only=True))
        self.role = dict(title='Marketing Manager', kind='job', url='https://example.org/position',
                         location='Worldwide · Remote', pay='USD 120,000 to 200,000 per year',
                         company='Example', summary='Lead marketing', source='test')

    def review(self, **data):
        return ranking.prep([dict(self.role, **data)], self.profile, [], '2026-01-01')[0]

    def test_single_range_and_user_minimum(self):
        self.assertEqual(self.review()['category'], 'match')
        self.profile['minimum_annual'] = 140000
        self.assertEqual(self.review()['category'], 'check')
        self.profile['minimum_annual'] = 250000
        self.assertIn('Below chosen floor', self.review()['checks'])

    def test_plain_text_salary(self):
        self.assertEqual(self.review(pay='USD 38,000/year')['category'], 'hold')
        self.assertEqual(self.review(pay='USD 90,000/year')['category'], 'match')
        self.assertEqual(self.review(pay='up to USD 135,000 annual')['category'], 'check')

    def test_uncertain_compensation(self):
        for pay in ('USD 125,000', 'GBP 120,000 annual', '', '$120,000 per year',
                    'OTE USD 160,000/year', 'USD 140,000/year + bonus',
                    'USD 180,000/year or GBP 100,000/year', 'USD 18,000/month'):
            with self.subTest(pay=pay):
                self.assertEqual(self.review(pay=pay)['category'], 'check')
        self.assertEqual(self.review(pay_market='Different region')['category'], 'check')
        self.assertEqual(self.review(summary='Pay varies by location')['category'], 'check')

    def test_advertised_and_confirmed_gigs(self):
        self.assertEqual(self.review(kind='gig', pay='USD 32 per hour')['category'], 'hold')
        self.assertEqual(self.review(kind='gig', pay='USD 115 per hour')['category'], 'check')
        terms = dict(kind='gig', pay='USD 900 fixed', currency='USD', fee_total=900,
                     fee_percent=10, expenses=10, total_hours=10, market_confirmed=True)
        self.assertEqual(self.review(**terms)['effective'], 80)
        self.assertEqual(self.review(**terms)['category'], 'match')
        self.assertEqual(self.review(**dict(terms, total_hours=15))['category'], 'hold')
        self.assertEqual(self.review(**dict(terms, expenses=None))['category'], 'check')

    def test_restrictions(self):
        for text in ('Applicants must reside in California.',
                     'All employees must come to the office in Berlin two days per week.',
                     'Open to US citizens only.',
                     'This role is fully onsite in New York. No remote work.',
                     'Work must be performed in the United States. No exceptions.',
                     'You must be based in Canada.', 'Mandatory office attendance.'):
            with self.subTest(text=text):
                self.assertEqual(self.review(summary=text)['category'], 'check')
        self.assertEqual(self.review(location='Remote')['category'], 'check')
        self.assertEqual(self.review(location='US only · Remote')['category'], 'hold')
        self.assertEqual(self.review(location='Worldwide except UK · Remote')['category'], 'hold')
        self.assertEqual(self.review(location='UK · Remote')['category'], 'match')

    def test_title_and_status(self):
        self.profile['exclude_titles'] = ['internship']
        for term in ('Intern', 'Internship'):
            self.assertIn('Excluded title', self.review(title='Marketing Manager '+term)['checks'])
        self.assertEqual(self.review(title='International Marketing Manager')['category'], 'match')
        self.assertEqual(self.review(status='closed')['category'], 'hold')

    def test_skills_only_profile(self):
        self.profile.update(roles=[], skills=['video editing'])
        self.assertEqual(self.review(summary='Video editing and production')['category'], 'match')
        self.assertEqual(self.review(summary='Photography')['category'], 'hold')

    def test_collector_preserves_salary_unit(self):
        source = dict(kind='ashby', id='test', store_body=True, attribution='Example')
        fields = dict(self.role, compensation={'summaryComponents': [dict(
            minValue=105000, maxValue=135000, currencyCode='USD', interval='Year',
            compensationType='Salary', summary='USD 105K–135K')]})
        row = normalize(source, fields)
        self.assertEqual(row['posted_band']['period'], 'Year')
        self.assertEqual(self.review(**row)['category'], 'match')
        self.profile['minimum_annual'] = 160000
        self.assertEqual(self.review(**row)['category'], 'hold')
        row = normalize(dict(source, store_body=False), fields)
        self.assertFalse(row.get('posted_band'))
        self.assertFalse(row['pay'])

    def test_no_multiple_markets_or_net_assumptions(self):
        self.assertEqual(self.review(posted_band={})['category'], 'check')
        self.assertEqual(self.review(annual_low=38000, market_confirmed=True, currency='USD')['category'], 'hold')
        self.assertEqual(self.review(annual_low=98000, market_confirmed=True, currency='USD')['category'], 'match')

    def test_feed_restrictions_beyond_excerpt(self):
        self.profile.update(home_terms=['India'],minimum_annual=100000)
        source=dict(kind='ashby',id='demo',store_body=True,attribution='Example')
        for restriction in ('Applicants must live in California.', 'US work authorization required.',
                            'Candidates are required to reside in Canada.', 'Only hiring in Canada.',
                            'We require candidates to reside in Canada.', 'Canadian residency is required.',
                            'This role requires candidates to reside in Canada.',
                            'We are unable to hire in India.', 'You must come to the office each week.'):
            with self.subTest(restriction=restriction):
                data=dict(self.role, salary='USD 130,000 per year', description='About our work. '*100+restriction)
                row=normalize(source,data)
                self.assertNotIn(restriction,row['summary'])
                self.assertEqual(self.review(**row)['category'],'check')
        self.assertEqual(self.review(summary='We are unable to hire in India.')['category'],'hold')
        bands='USD 130,000–155,000 per year for US, USD 55,000–80,000 per year for India'
        for field in ('salary','description'):
            row=normalize(source,dict(self.role,**{field:bands}))
            self.assertEqual(self.review(**row)['category'],'check')
        for intro in ('Base salary by country. ', ''):
            for structured in (False, True):
                text='General information. '*100+intro+'US: USD 130,000–155,000 per year. India: USD 55,000–80,000 per year.'
                job=dict(self.role, description=text)
                if structured:
                    job['compensation']={'summaryComponents':[dict(minValue=130000, maxValue=155000,
                        currencyCode='USD',interval='Year',compensationType='Salary')]}
                row=normalize(source,job)
                self.assertTrue(row['market_note'])
                self.assertEqual(self.review(**row)['category'],'check')


if __name__ == '__main__':
    unittest.main()
