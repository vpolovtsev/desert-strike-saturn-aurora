"""Print a clean-pilot controller tour. Use with emulator.ps1 -Scenario.

Each .fly step drives the real wing with pad inputs; chart rewards are checked
in an ordinary campaign armory, not an isolated expedition fixture.
"""
import argparse
import json


def tour(fleets):
    steps=[dict(wait_ms=18100,key='START')]
    def key(button,delay=400,**kw): steps.append(dict(key=button,wait_ms=delay,**kw))
    race=0
    for r in fleets:
        while race!=r:
            key('RIGHT'); race=(race+1)%3
        key('Y',650); steps.append(dict(wait_ms=500,capture=f'r{r}-desk'))
        for c in range(3):
            steps.append(dict(wait_ms=800,capture=f'r{r}-c{c}-desk',state=f'r{r}-c{c}-desk'))
            key('A',350)
            steps.append(dict(wait_ms=1050,capture=f'r{r}-c{c}-world',state=f'r{r}-c{c}-world'))
            steps.append(dict(wait_ms=2300,capture=f'r{r}-c{c}-field',state=f'r{r}-c{c}-field',paired=True))
            steps.append(dict(fly=f'r{r}-c{c}'))
            key('START',500)
        key('B',850); key('START',1150); key('A',1300)
        # Let the pilot observe the actual scene before skipping a carrier
        # or landing. Otherwise a late CD cut can swallow a timed tap.
        steps.append(dict(wait_ms=750,fly='arrival'))
        key('A',700); key('C',1500)
        steps.append(dict(wait_ms=750,capture=f'r{r}-ace',state=f'r{r}-ace'))
        key('B'); key('Y'); key('UP'); key('A'); key('B')
    return steps


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('fleet',choices=('0','1','2','all'),default='all',nargs='?')
    v=p.parse_args().fleet
    print(json.dumps(tour(range(3) if v=='all' else [int(v)]),indent=2))
