"""Held-out, manually specified test items — not used in the embedding examples."""
import csv
from pathlib import Path
TESTS={
'driver_season_performance':[
'How many points did Charles Leclerc collect in the 2022 season?',
'Count Max Verstappen victories during 2021.',
'What was Fernando Alonso average finishing position in 2013?',
'Number of podium finishes for Lewis Hamilton in 2019?',
'How many wins did Sebastian Vettel achieve in 2011?',
'Give me Lando Norris points for 2023.' ],
'driver_circuit_performance':[
'What is Lewis Hamilton podium count at Monza?',
'How often did Fernando Alonso win at Silverstone?',
'Average finish of Sebastian Vettel at Monaco?',
'How many starts did Lewis Hamilton make at Spa?',
'Total wins for Max Verstappen at the Silverstone circuit?',
'How many podiums for Charles Leclerc at Monaco?'],
'constructor_performance':[
'How many race points did Mercedes earn in 2020?',
'Count McLaren race wins for the 2012 season.',
'Total podiums scored by Ferrari in 2021?',
'How reliable was Williams from 2015 to 2020?',
'What was Red Bull classified finish rate in 2022?',
'How many victories for Alpine in 2023?'],
'head_to_head':[
'Compare Sebastian Vettel versus Charles Leclerc in 2019.',
'Between Hamilton and Rosberg who finished ahead more in 2015?',
'Who outqualified Norris vs Ricciardo during 2021?',
'Head to head: Alonso and Button in 2016?',
'Which was ahead more often, Schumacher or Barrichello?',
'Compare Vettel vs Raikkonen in qualifying for 2017.'],
'race_results':[
'Who won the 2020 British Grand Prix?',
'List the podium finishers in the 2022 Abu Dhabi Grand Prix.',
'Give me the top 10 at the 2023 Italian GP.',
'What were the final race results of the 2021 Monaco Grand Prix?',
'Name the winner at the 2018 Australian Grand Prix.',
'Who finished first in the 2023 Bahrain GP?'],
'circuit_facts':[
'Where is the Interlagos circuit located?',
'What is the altitude of the Bahrain circuit?',
'Which country contains the Monza track?',
'How many races held at Silverstone between 2010 and 2020?',
'Where is Spa race track?',
'What is the elevation of the Red Bull Ring circuit?'],
'qualifying_performance':[
'Who secured pole at the 2020 Belgian GP?',
'Show qualifying positions for the 2023 Spanish Grand Prix.',
'How many Q3 sessions did Lewis Hamilton reach in 2016?',
'What were the Q1 qualifying times at the 2019 British GP?',
'Who qualified first at the 2022 Monaco GP?',
'List the Q2 times at the 2021 Italian Grand Prix.'],
'grid_position_gains':[
'Who gained the most positions from the grid at 2021 British GP?',
'How many grid places did Lando Norris gain at the 2022 Miami Grand Prix?',
'Which driver dropped the most places at the 2023 Qatar GP?',
'Biggest grid-to-finish improvement at 2020 Turkish Grand Prix?',
'Who lost the most starting positions at the 2018 Monaco GP?',
'How many places did Vettel climb from the starting grid at 2019 German GP?'],
'pit_stops_strategy':[
'Fastest pit stop at the 2022 Abu Dhabi Grand Prix?',
'How many pit stops did Hamilton make in the 2021 Turkish GP?',
'What was the average number of pit stops in the 2023 Monaco Grand Prix?',
'Which driver had the quickest pit stop at the 2019 British GP?',
'Display pit stop details for Norris at the 2020 Bahrain Grand Prix.',
'Number of pit stops by Leclerc in the 2022 Spanish GP?'],
'season_and_history':[
'How many drivers competed during 2016?',
'Who led the Grand Prix points standings in 2020?',
'Count the constructors racing in the 2019 season.',
'Which drivers switched teams between 2018 and 2019?',
'How many teams took part in the 2023 championship?',
'Who was the points leader in 2017?'],
'podium_prediction':[
'Predict a podium finish for Hamilton in the 2022 Bahrain GP.',
'Estimate the probability that Charles Leclerc gets a podium in 2024 Monaco.',
'What are Norris chances of a podium at Silverstone in 2023?',
'Can you predict if Verstappen finishes top three at the 2021 Dutch GP?',
'Give a pre-race podium probability for Alonso at the 2020 Spanish GP.',
'Predict the podium outcome for Sainz at the 2024 Miami Grand Prix.'],
'out_of_scope':[
'Will it rain in Cairo tomorrow?',
'What is the monthly salary of Max Verstappen?',
'Give me Formula 1 tyre compound used in every lap of 2021 Monaco.',
'Which team won the football league in 2020?',
'What is the live GPS telemetry of Hamilton right now?',
'How many sprint points were awarded in 2023?']}

if __name__=='__main__':
    dest=Path(__file__).resolve().parent/'tests'/'intent_test_set.csv'
    with dest.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f);w.writerow(['question','gold_intent'])
        for label,qs in TESTS.items():
            for q in qs:w.writerow([q,label])
    print('Wrote',len(TESTS)*6,'held-out questions to',dest)
