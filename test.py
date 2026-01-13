
from datamule import Submission

sub = Submission(url='https://www.sec.gov/Archives/edgar/data/808326/000119312524016707/0001193125-24-016707.txt')

for doc in sub:
    if doc.type == 'DEF 14A':
        doc.visualize()