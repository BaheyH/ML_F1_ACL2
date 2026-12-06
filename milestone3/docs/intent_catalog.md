# Graph retrieval intent catalogue

Slots are canonical Member 1 entity keys and have the same names as the
Cypher parameters. Each named template accepts the slots shown below.
See the [QA set](../evaluation/graph_retrieval_qa.json) for additional questions,
full expected rows, and data provenance.

| Intent | Metric / template | Entity slots | Named columns | Example and result |
| --- | --- | --- | --- | --- |
| `driver_season_performance` | `points` / `driver_season_points` | driver_id, year | driver_id, driver_name, season_year, total_points, race_entries | How many points did Lewis Hamilton score in 2021? Driver points in one season. |
| `driver_season_performance` | `wins` / `driver_season_wins` | driver_id, year | driver_id, driver_name, season_year, wins, race_entries | How many wins did Lewis Hamilton get in 2021? Driver wins in one season. |
| `driver_season_performance` | `podiums` / `driver_season_podiums` | driver_id, year | driver_id, driver_name, season_year, podiums, race_entries | How many podiums did Lewis Hamilton get in 2021? Driver podiums in one season. |
| `driver_season_performance` | `average_finish` / `driver_season_average_finish` | driver_id, year | driver_id, driver_name, season_year, average_finish, eligible_starts | What was Lewis Hamilton average finishing position in 2021? Average driver finish in one season. |
| `driver_circuit_performance` | `wins` / `driver_circuit_wins` | driver_id, circuit_id (optional year, start_year, end_year) | driver_id, driver_name, circuit_id, circuit_name, wins, race_entries | How many wins did Lewis Hamilton have at Monza? Driver circuit wins. |
| `driver_circuit_performance` | `podiums` / `driver_circuit_podiums` | driver_id, circuit_id (optional year, start_year, end_year) | driver_id, driver_name, circuit_id, circuit_name, podiums, race_entries | How many podiums did Lewis Hamilton have at Monza? Driver circuit podiums. |
| `driver_circuit_performance` | `average_finish` / `driver_circuit_average_finish` | driver_id, circuit_id (optional year, start_year, end_year) | driver_id, driver_name, circuit_id, circuit_name, average_finish, eligible_starts | What was Lewis Hamilton average finishing position at Monza? Driver circuit average finish. |
| `driver_circuit_performance` | `starts` / `driver_circuit_starts` | driver_id, circuit_id (optional year, start_year, end_year) | driver_id, driver_name, circuit_id, circuit_name, starts | How many starts did Lewis Hamilton make at Monza? Driver circuit starts. |
| `constructor_performance` | `points` / `constructor_points` | constructor_id (optional year, start_year, end_year) | constructor_id, constructor_name, total_points, entries | How many points did Ferrari score in 2021? Constructor Grand Prix points candidate. |
| `constructor_performance` | `wins` / `constructor_wins` | constructor_id (optional year, start_year, end_year) | constructor_id, constructor_name, wins, entries | How many wins did Ferrari have in 2021? Constructor wins candidate. |
| `constructor_performance` | `podiums` / `constructor_podiums` | constructor_id (optional year, start_year, end_year) | constructor_id, constructor_name, podiums, entries | How many podiums did Ferrari have in 2021? Constructor podiums candidate. |
| `constructor_performance` | `reliability` / `constructor_reliability` | constructor_id (optional year, start_year, end_year) | constructor_id, constructor_name, entries, classified, reliability | What was Ferrari reliability in 2021? M2 classified-finish reliability. |
| `head_to_head` | `race_finishes` / `head_to_head_race_finishes` | driver_a_id, driver_b_id (optional constructor_id, year, start_year, end_year) | driver_a_id, driver_a_name, driver_b_id, driver_b_name, shared_races, driver_a_ahead, driver_b_ahead, ties | Compare Lewis Hamilton versus Valtteri Bottas in 2021. Shared-race finish comparison candidate. |
| `head_to_head` | `qualifying` / `head_to_head_qualifying` | driver_a_id, driver_b_id (optional constructor_id, year, start_year, end_year) | driver_a_id, driver_a_name, driver_b_id, driver_b_name, shared_qualifying_sessions, driver_a_ahead, driver_b_ahead, ties | Compare Lewis Hamilton versus Valtteri Bottas in qualifying in 2021. Shared-session qualifying comparison candidate. |
| `race_results` | `winner` / `race_winner` | race_id | race_id, race_name, race_date, position_order, driver_id, driver_name, constructor_name, points, status | Who won the 2019 German Grand Prix? Race winner candidate. |
| `race_results` | `podium` / `race_podium` | race_id | race_id, race_name, race_date, position_order, driver_id, driver_name, constructor_name, points, status | List the podium finishers in the 2019 German Grand Prix. Race podium candidate. |
| `race_results` | `top_10` / `race_top_10` | race_id | race_id, race_name, race_date, position_order, driver_id, driver_name, constructor_name, points, status | Show the top ten final race results for the 2019 German Grand Prix. Race top ten candidate. |
| `race_results` | `classification` / `race_classification` | race_id | race_id, race_name, race_date, position, position_order, grid, driver_id, driver_name, constructor_name, points, status | What was the final classification of the German Grand Prix in 2019? Bounded race classification candidate. |
| `circuit_facts` | `location` / `circuit_location` | circuit_id | circuit_id, circuit_name, location, country | Where is the 2019 German Grand Prix circuit located? Stored circuit location. |
| `circuit_facts` | `altitude` / `circuit_altitude` | circuit_id | circuit_id, circuit_name, altitude_metres | What altitude is the Spa circuit above sea level? Stored circuit altitude. |
| `circuit_facts` | `race_count` / `circuit_race_count` | circuit_id (optional year, start_year, end_year) | circuit_id, circuit_name, race_count | How many races were hosted at Silverstone in 2019? Races hosted at a circuit. |
| `circuit_facts` | `country` / `circuit_country` | circuit_id | circuit_id, circuit_name, country | Which country hosts the Suzuka track? Stored circuit country. |
| `qualifying_performance` | `pole` / `qualifying_pole` | race_id | race_id, race_name, driver_id, driver_name, constructor_name, qualifying_position, q1, q2, q3 | Who qualified first at the 2019 German Grand Prix? Pole sitter. |
| `qualifying_performance` | `positions` / `qualifying_positions` | race_id | race_id, race_name, qualifying_position, driver_id, driver_name, constructor_name | Show qualifying positions from the 2019 German Grand Prix. Qualifying classification. |
| `qualifying_performance` | `q3_appearances` / `qualifying_q3_appearances` | driver_id, year | driver_id, driver_name, season_year, q3_appearances | How many Q3 sessions did Lewis Hamilton reach in 2021? Q3 appearances. |
| `qualifying_performance` | `q_times` / `qualifying_q_times` | race_id | race_id, race_name, qualifying_position, driver_id, driver_name, constructor_name, q1, q2, q3 | What were the Q1 times at the 2019 German Grand Prix? Stored qualifying times. |
| `grid_position_gains` | `largest_gain` / `grid_largest_gain` | race_id | race_id, driver_id, driver_name, grid, position_order, positions_change | Which driver improved the most positions at the 2019 German Grand Prix? Largest grid gain candidate. |
| `grid_position_gains` | `driver_gain` / `grid_driver_gain` | race_id, driver_id | race_id, driver_id, driver_name, grid, position_order, positions_change, status | How many positions did Lewis Hamilton gain from the grid at the 2019 German Grand Prix? Driver grid gain candidate. |
| `grid_position_gains` | `largest_loss` / `grid_largest_loss` | race_id | race_id, driver_id, driver_name, grid, position_order, positions_change | Which driver lost the most positions at the 2019 German Grand Prix? Largest grid loss candidate. |
| `pit_stops_strategy` | `fastest` / `pit_fastest` | race_id | race_id, race_name, event_id, driver_id, driver_name, stop_number, lap, duration, milliseconds | What was the quickest pit stop during the 2019 German Grand Prix? Fastest pit-stop events. |
| `pit_stops_strategy` | `driver_count` / `pit_driver_count` | race_id, driver_id | race_id, race_name, driver_id, driver_name, pit_stop_count | How many pit stops did Lewis Hamilton make at the 2019 German Grand Prix? Driver pit-stop count. |
| `pit_stops_strategy` | `average_count` / `pit_average_count` | race_id | race_id, race_name, eligible_drivers, drivers_with_stops, average_pit_stop_count | What was the average number of pit stops at the 2019 German Grand Prix? Average pit-stop count candidate, explicitly including zero-stop drivers. |
| `pit_stops_strategy` | `driver_stops` / `pit_driver_stops` | race_id, driver_id | race_id, race_name, driver_id, driver_name, event_id, stop_number, lap, duration, milliseconds | Show pit stop details for Lewis Hamilton at the 2019 German Grand Prix. Driver pit-stop detail. |
| `season_and_history` | `driver_count` / `season_driver_count` | year | season_year, driver_count | How many drivers raced in the 2021 season? Season driver count. |
| `season_and_history` | `team_count` / `season_team_count` | year | season_year, team_count | How many teams competed in the 2021 season? Season constructor count. |
| `season_and_history` | `points_leader` / `season_points_leader` | year | season_year, driver_id, driver_name, total_points | Who led the points table in 2021? Season points leader candidate. |
| `season_and_history` | `team_changes` / `season_team_changes` | year, end_year | driver_id, driver_name, start_year, start_constructor_name, end_year, end_constructor_name | Which drivers switched teams between 2020 and 2021? M2-style team-change candidate. |

`out_of_scope` returns a refusal and preserves the active conversation context.
`podium_prediction` returns `prediction_view` for the app to route. Neither has
a graph retrieval template. See the [integration guide](member2_integration.md)
for policy gates and compliance evidence.
