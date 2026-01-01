import pandas as pd

def calculate_delays(df_results):
    """
    Calcola i ritardi statistici per ogni squadra.
    df_results deve contenere: date, home_team, away_team, home_goals, away_goals.
    """
    if df_results.empty:
        return pd.DataFrame()

    # Assicuriamoci che la data sia in formato datetime e ordinata
    df_results['date'] = pd.to_datetime(df_results['date'])
    
    # --- FIX: Filtriamo SOLO i match già giocati (goals non None) ---
    df_played = df_results[df_results['home_goals'].notna()].copy()
    df_played = df_played.sort_values(by='date', ascending=True)

    print(f"[*] Analisi: Match giocati trovati: {len(df_played)}")
    if df_played.empty:
        print("[!] Nessun match giocato trovato per il calcolo ritardi.")
        return pd.DataFrame()

    teams = pd.concat([df_played['home_team'], df_played['away_team']]).unique()
    delay_stats = []

    for team in teams:
        # Filtra tutti i match della squadra
        team_matches = df_played[(df_played['home_team'] == team) | (df_played['away_team'] == team)].copy()
        team_matches = team_matches.sort_values(by='date', ascending=False) # Dalla più recente
        
        # Filtra solo match in casa/trasferta per ritardi specifici
        home_matches = team_matches[team_matches['home_team'] == team].copy()
        away_matches = team_matches[team_matches['away_team'] == team].copy()

        def get_delay(matches, condition_func):
            delay = 0
            for _, match in matches.iterrows():
                if condition_func(match, team):
                    break
                delay += 1
            return delay

        # 1. Ritardo Pareggio (Globale)
        r_pareggio = get_delay(team_matches, lambda m, t: m['home_goals'] == m['away_goals'])
        
        # 2. Ritardo Vittoria (Globale)
        r_vincita = get_delay(team_matches, lambda m, t: 
            (m['home_team'] == t and m['home_goals'] > m['away_goals']) or 
            (m['away_team'] == t and m['away_goals'] > m['home_goals']))

        # 3. Ritardo Vittoria Casa (Solo match in casa)
        r_vincita_casa = get_delay(home_matches, lambda m, t: m['home_goals'] > m['away_goals'])

        # 4. Ritardo Vittoria Trasferta (Solo match fuori)
        r_vincita_fuori = get_delay(away_matches, lambda m, t: m['away_goals'] > m['home_goals'])

        # 5. Ritardo Over 2.5 (Globale)
        r_over25 = get_delay(team_matches, lambda m, t: (m['home_goals'] + m['away_goals']) > 2.5)
        
        # 6. Ritardo Over 3.5 (Globale)
        r_over35 = get_delay(team_matches, lambda m, t: (m['home_goals'] + m['away_goals']) > 3.5)

        # 7. Ritardo Goal (Entrambe segnano - Globale)
        r_goal = get_delay(team_matches, lambda m, t: m['home_goals'] > 0 and m['away_goals'] > 0)
        
        # 8. Ritardo No Goal (Almeno una non segna)
        r_nogoal = get_delay(team_matches, lambda m, t: m['home_goals'] == 0 or m['away_goals'] == 0)

        # 9. Ritardo Under 2.5
        r_under25 = get_delay(team_matches, lambda m, t: (m['home_goals'] + m['away_goals']) < 2.5)

        # 10. Ritardo Under 3.5
        r_under35 = get_delay(team_matches, lambda m, t: (m['home_goals'] + m['away_goals']) < 3.5)

        # 11. Ritardo Segna Casa (Squadra in casa segna almeno 1 gol)
        r_segna_casa = get_delay(home_matches, lambda m, t: m['home_goals'] > 0)

        # 12. Ritardo Segna Fuori (Squadra fuori segna almeno 1 gol)
        r_segna_fuori = get_delay(away_matches, lambda m, t: m['away_goals'] > 0)

        delay_stats.append({
            'Squadra': team,
            'Rit. Pareggio': r_pareggio,
            'Rit. Vittoria': r_vincita,
            'Rit. Vinc. Casa': r_vincita_casa,
            'Rit. Vinc. Fuori': r_vincita_fuori,
            'Rit. Over 2.5': r_over25,
            'Rit. Under 2.5': r_under25,
            'Rit. Over 3.5': r_over35,
            'Rit. Under 3.5': r_under35,
            'Rit. Goal': r_goal,
            'Rit. No Goal': r_nogoal,
            'Rit. Segna Casa': r_segna_casa,
            'Rit. Segna Fuori': r_segna_fuori
        })

    return pd.DataFrame(delay_stats).sort_values(by='Rit. Pareggio', ascending=False)

def get_suggestions(df_results, df_standings):
    """
    Genera suggerimenti (Value Bets) basati sui ritardi e sul contesto.
    Nuova distribuzione pesi: Ritardo 50pt, Forza 30pt, Calendario 10pt, Forma 10pt, Rarità 5pt
    """
    if df_results.empty or df_standings.empty:
        return []

    # 1. Calcola Ritardi
    df_delays = calculate_delays(df_results)
    
    # 2. Identifica match futuri
    df_results['date'] = pd.to_datetime(df_results['date'])
    df_played = df_results[df_results['home_goals'].notna()].copy()
    future_matches = df_results[df_results['home_goals'].isna()].sort_values(by='date')
    
    # Pulizia xG Diff in classifica
    if 'xG Diff' not in df_standings.columns and 'xG' in df_standings.columns and 'xGA' in df_standings.columns:
        df_standings['xG Diff'] = df_standings['xG'] - df_standings['xGA']

    # 3. CALCOLO RARITÀ EVENTO (% occorrenza stagionale)
    total_matches = len(df_played)
    if total_matches == 0:
        return []
    
    event_probabilities = {
        'Pareggio': (df_played['home_goals'] == df_played['away_goals']).sum() / total_matches * 100,
        'Vittoria': ((df_played['home_goals'] > df_played['away_goals']) | (df_played['home_goals'] < df_played['away_goals'])).sum() / total_matches * 100,
        'Vittoria Casa': (df_played['home_goals'] > df_played['away_goals']).sum() / total_matches * 100,
        'Vittoria Trasferta': (df_played['home_goals'] < df_played['away_goals']).sum() / total_matches * 100,
        'Over 2.5': ((df_played['home_goals'] + df_played['away_goals']) > 2.5).sum() / total_matches * 100,
        'Under 2.5': ((df_played['home_goals'] + df_played['away_goals']) < 2.5).sum() / total_matches * 100,
        'Over 3.5': ((df_played['home_goals'] + df_played['away_goals']) > 3.5).sum() / total_matches * 100,
        'Under 3.5': ((df_played['home_goals'] + df_played['away_goals']) < 3.5).sum() / total_matches * 100,
        'Goal': ((df_played['home_goals'] > 0) & (df_played['away_goals'] > 0)).sum() / total_matches * 100,
        'No Goal': ((df_played['home_goals'] == 0) | (df_played['away_goals'] == 0)).sum() / total_matches * 100,
        'Segna Casa': (df_played['home_goals'] > 0).sum() / total_matches * 100,
        'Segna Trasferta': (df_played['away_goals'] > 0).sum() / total_matches * 100
    }

    suggestions = []
    
    # Mercati con SOGLIE DINAMICHE
    market_configs = {
        'Rit. Pareggio': ['Pareggio', 5],
        'Rit. Vittoria': ['Vittoria', 4],
        'Rit. Vinc. Casa': ['Vittoria Casa', 4],
        'Rit. Vinc. Fuori': ['Vittoria Trasferta', 4],
        'Rit. Over 2.5': ['Over 2.5', 3],
        'Rit. Under 2.5': ['Under 2.5', 4],
        'Rit. Over 3.5': ['Over 3.5', 5],
        'Rit. Under 3.5': ['Under 3.5', 3],
        'Rit. Goal': ['Goal', 3],
        'Rit. No Goal': ['No Goal', 4],
        'Rit. Segna Casa': ['Segna Casa', 3],
        'Rit. Segna Fuori': ['Segna Trasferta', 3]
    }

    for _, row in df_delays.iterrows():
        team = row['Squadra']
        
        for col, config in market_configs.items():
            market_name, min_threshold = config
            delay = row[col]
            
            if delay < min_threshold: continue
            
            # Calcolo Confidence (Totale Max: 105 pt)
            score = 0
            reasons = []

            # A. Peso Ritardo (max 50 pt) - 48%
            delay_factor = delay / min_threshold
            delay_pts = min(delay_factor * 20, 50)
            score += delay_pts
            reasons.append(f"Ritardo {delay} match (soglia {min_threshold})")

            # B. Forza della Squadra & xG (max 30 pt) - 29%
            try:
                team_data = df_standings[df_standings['Squad'] == team].iloc[0]
                ppm = float(team_data.get('Pts', 0)) / float(team_data.get('MP', 1))
                xg_diff = float(team_data.get('xG Diff', 0))
                
                # Bonus PPM (max 20 pt)
                ppm_pts = min(ppm * 8, 20)
                score += ppm_pts
                
                # Bonus xG (max 10 pt)
                if xg_diff > 0.5 and ('Vittoria' in market_name or 'Segna' in market_name or 'Over' in market_name):
                    score += 10
                    reasons.append(f"xG Diff +{xg_diff:.1f}: attacco produttivo")
                elif xg_diff < -0.5 and 'Under' in market_name:
                    score += 10
                    reasons.append(f"xG Diff {xg_diff:.1f}: pochi gol")
            except:
                pass

            # C. Calendario (max 10 pt) - 9%
            next_m = future_matches[(future_matches['home_team'] == team) | (future_matches['away_team'] == team)].head(1)
            if not next_m.empty:
                is_home = next_m.iloc[0]['home_team'] == team
                opponent = next_m.iloc[0]['away_team'] if is_home else next_m.iloc[0]['home_team']
                
                try:
                    team_data = df_standings[df_standings['Squad'] == team].iloc[0]
                    opp_data = df_standings[df_standings['Squad'] == opponent].iloc[0]
                    
                    team_pts = float(team_data.get('Pts', 0))
                    opp_pts = float(opp_data.get('Pts', 0))
                    pts_diff = team_pts - opp_pts
                    
                    if pts_diff >= 10:
                        score += 10
                        reasons.append(f"Match favorevole vs {opponent} ({pts_diff:+.0f} pt)")
                    elif pts_diff <= -10:
                        score -= 5
                        reasons.append(f"Match difficile vs {opponent} ({pts_diff:+.0f} pt)")
                except:
                    pass

            # D. Forma Recente (max 10 pt) - 9%
            t_matches = df_results[((df_results['home_team'] == team) | (df_results['away_team'] == team)) & (df_results['home_goals'].notna())].tail(5)
            last_5_pts = 0
            for _, m in t_matches.iterrows():
                is_home = m['home_team'] == team
                h_g, a_g = m['home_goals'], m['away_goals']
                if h_g == a_g: last_5_pts += 1
                elif (is_home and h_g > a_g) or (not is_home and a_g > h_g): last_5_pts += 3
            
            form_pts = (last_5_pts / 15) * 10
            score += form_pts

            # E. Rarità Evento (max 5 pt) - 5%
            # LOGICA INVERTITA: Eventi frequenti con ritardo lungo sono più significativi
            event_prob = event_probabilities.get(market_name, 50)
            if event_prob > 50:  # Eventi frequenti (es. Over 2.5 55%)
                rarity_pts = 5
                reasons.append(f"Evento frequente ({event_prob:.0f}%) con ritardo alto")
            elif event_prob > 30:  # Eventi medi
                rarity_pts = 3
            else:  # Eventi rari (es. Pareggio 26%)
                rarity_pts = 1
            score += rarity_pts

            # F. BONUS POSIZIONE per Over 2.5/3.5 (max 5 pt)
            # Se entrambe le squadre sono in top 10, è più probabile un match con gol
            if 'Over' in market_name and not next_m.empty:
                try:
                    team_data = df_standings[df_standings['Squad'] == team].iloc[0]
                    opp_data = df_standings[df_standings['Squad'] == opponent].iloc[0]
                    
                    team_pos = df_standings[df_standings['Squad'] == team].index[0] + 1  # 1-indexed
                    opp_pos = df_standings[df_standings['Squad'] == opponent].index[0] + 1
                    
                    # Entrambe in top 10 (Alta o Media classifica)
                    if team_pos <= 10 and opp_pos <= 10:
                        score += 5
                        reasons.append(f"Match top 10: più gol attesi")
                except:
                    pass

            # G. BONUS MEDIA GOL STORICA per Over/Under (max 5 pt)
            # Basato su media gol Serie A ultime 3 stagioni: 2.58 gol/partita
            if ('Over' in market_name or 'Under' in market_name) and not next_m.empty:
                try:
                    team_data = df_standings[df_standings['Squad'] == team].iloc[0]
                    opp_data = df_standings[df_standings['Squad'] == opponent].iloc[0]
                    
                    # Media gol fatti/subiti per squadra
                    team_gf_avg = float(team_data.get('GF', 0)) / float(team_data.get('MP', 1))
                    team_ga_avg = float(team_data.get('GA', 0)) / float(team_data.get('MP', 1))
                    opp_gf_avg = float(opp_data.get('GF', 0)) / float(opp_data.get('MP', 1))
                    opp_ga_avg = float(opp_data.get('GA', 0)) / float(opp_data.get('MP', 1))
                    
                    # Media gol attesa per il match
                    expected_goals = (team_gf_avg + opp_ga_avg + opp_gf_avg + team_ga_avg) / 2
                    
                    # Confronto con media storica Serie A (2.58)
                    if 'Over 2.5' in market_name and expected_goals > 2.8:
                        score += 5
                        reasons.append(f"Media gol attesa: {expected_goals:.1f} (alta)")
                    elif 'Over 3.5' in market_name and expected_goals > 3.2:
                        score += 5
                        reasons.append(f"Media gol attesa: {expected_goals:.1f} (molto alta)")
                    elif 'Under 2.5' in market_name and expected_goals < 2.3:
                        score += 5
                        reasons.append(f"Media gol attesa: {expected_goals:.1f} (bassa)")
                    elif 'Under 3.5' in market_name and expected_goals < 2.8:
                        score += 3
                        reasons.append(f"Media gol attesa: {expected_goals:.1f}")
                except:
                    pass

            suggestions.append({
                'Squadra': team,
                'Evento': market_name,
                'Ritardo': delay,
                'Confidenza': min(round(score), 100),
                'Motivazioni': ", ".join(reasons)
            })

    # Ritorna tutti i suggerimenti validi, ordinati per confidenza
    return sorted(suggestions, key=lambda x: x['Confidenza'], reverse=True)
