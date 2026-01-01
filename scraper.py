import pandas as pd
from playwright.sync_api import sync_playwright
from io import StringIO
import time
import importlib

def normalize_team_name(name):
    """Normalizza i nomi delle squadre per coerenza tra tabelle diverse."""
    if not isinstance(name, str): return name
    # Rimuove spazi extra e converte in modo standard
    name = name.strip()
    # Esempi di mapping se necessario (FBref di solito è coerente, ma per sicurezza)
    mapping = {
        "Milan": "Milan",
        "Inter": "Inter",
        "AS Roma": "Roma",
        "Hellas Verona": "Verona"
    }
    return mapping.get(name, name)

def get_serie_a_standings():
    """
    Scrapes the current Serie A standings from FBref using Playwright.
    Bypasses 403 errors by using a real browser.
    """
    url = "https://fbref.com/en/comps/11/Serie-A-Stats"
    
    print(f"[*] Avvio browser Playwright per: {url}...")
    
    with sync_playwright() as p:
        # We use chromium in headless mode
        browser = p.chromium.launch(headless=True)
        # Create a realistic context
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()
        
        try:
            # Navigate to URL
            print("[*] Navigazione in corso...")
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            
            # Wait a few seconds for any dynamic content/redirects
            time.sleep(5)
        except Exception as e:
            print(f"[!] Errore nel caricamento: {e}")
            page.screenshot(path="debug_scraper_load.png")
            browser.close()
            return None
        
        try:
            # Get the page content
            content = page.content()
            
            # Use Pandas to read the tables
            html_content = StringIO(content)
            # Use lxml flavor
            tables = pd.read_html(html_content, flavor='lxml')
            
            standings_table = None
            for table in tables:
                # We check for our key metrics. FBref often has multi-index headers.
                # If it's a multi-index, we'll flatten it.
                if isinstance(table.columns, pd.MultiIndex):
                    # Convert each level to string before joining
                    table.columns = [' '.join(map(str, col)).strip() for col in table.columns.values]
                else:
                    # Ensure all column names are strings
                    table.columns = [str(c) for c in table.columns]
                
                # Check for columns (we check substrings because of multi-index flattening)
                cols_str = ' '.join(map(str, table.columns))
                if 'Squad' in cols_str and 'xG' in cols_str:
                    standings_table = table
                    break
            
            if standings_table is None:
                print("[!] Tabella non trovata nel contenuto della pagina.")
                return None
            
            # Mapping columns carefully
            # We look for substrings to identify columns, prioritizing exact or "total" matches
            potential_cols = list(standings_table.columns)
            final_mapping = {}

            # Priority 1: Exact matches or very close
            # Mapping esplicito per Serie A
            final_mapping = {
                'Squad': 'Squad',
                'MP': 'MP',
                'GF': 'GF',
                'GA': 'GA',
                'Pts': 'Pts',
                'xG': 'xG',
                'xGA': 'xGA'
            }
            
            # Selection and cleaning
            df = standings_table[list(final_mapping.values())].copy()
            df.columns = list(final_mapping.keys())
            
            # Normalizzazione Nomi Squadre
            df['Squad'] = df['Squad'].apply(normalize_team_name)
            
            # Priority 2: Substring matches if not found (excluding /90 or per match)
            # This section is now redundant if final_mapping is hardcoded and complete,
            # but kept for consistency with the provided snippet structure.
            for target in ['Squad', 'MP', 'GF', 'xG', 'xGA']:
                if target not in final_mapping:
                    for col in potential_cols:
                        c_upper = str(col).upper()
                        t_upper = target.upper()
                        if t_upper in c_upper and '/90' not in c_upper and 'PER' not in c_upper:
                            if target == 'xG' and 'XGA' in c_upper: continue # Avoid xGA for xG
                            final_mapping[target] = col
                            break

            print(f"[*] Mapping trovato: {final_mapping}")

            if len(final_mapping) < 5:
                print(f"[!] Errore: Non tutte le colonne sono state identificate. Trovate: {list(final_mapping.keys())}")
                print(f"[*] Colonne disponibili: {list(standings_table.columns)}")
                return None

            # Selection and cleaning
            df = standings_table[list(final_mapping.values())].copy()
            df.columns = list(final_mapping.keys())
            
            # Use .loc to avoid SettingWithCopy warnings and ensure alignment
            # First, convert MP to string to avoid issues with digit check
            df['MP'] = df['MP'].astype(str)
            df = df[df['MP'].str.isnumeric()].copy()
            
            # Keep only the first 20 rows (Serie A standard) if needed, but let's be flexible
            df = df.reset_index(drop=True)
            
            browser.close()
            return df

        except Exception as e:
            print(f"[!] Errore durante lo scraping con Playwright: {e}")
            browser.close()
            return None

def get_full_season_results():
    """
    Scarica tutti i risultati della stagione corrente da FBref.
    Estrae: Data, Squadra Casa, Squadra Fuori, Punteggio, Goal Casa, Goal Fuori.
    """
    url = "https://fbref.com/en/comps/11/schedule/Serie-A-Scores-and-Fixtures"
    print(f"[*] Recupero risultati stagionali da: {url}...")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
        page = context.new_page()
        
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(3) # Attesa per rendering tabelle
            content = page.content()
            browser.close()
            
            html_content = StringIO(content)
            tables = pd.read_html(html_content, flavor='lxml')
            
            results_table = None
            for table in tables:
                if 'Home' in table.columns and 'Score' in table.columns:
                    results_table = table
                    break
            
            if results_table is None:
                print("[!] Tabella risultati non trovata.")
                return None
            
            # Pulizia e Selezione
            # FBref a volte ha righe di separazione (es. "Week 1")
            df = results_table[['Date', 'Home', 'Score', 'Away']].copy()
            
            # Rimuove righe di intestazione ripetute o non numeriche
            df = df[df['Date'].str.contains(r'\d{4}-\d{2}-\d{2}', na=False)]
            
            # Parsing Score (Home-Away)
            # Nota: FBref usa l'en-dash '–' (unicode \u2013) invece del trattino '-'
            def parse_goals(score_str, idx):
                try:
                    if pd.isna(score_str) or str(score_str).strip() == "":
                        return None
                    # Sostituisce eventuali varianti di trattini
                    s = str(score_str).replace('–', '-').replace('—', '-')
                    parts = s.split('-')
                    if len(parts) < 2: return None
                    return int(parts[idx].strip())
                except:
                    return None

            df['home_goals'] = df['Score'].apply(lambda x: parse_goals(x, 0))
            df['away_goals'] = df['Score'].apply(lambda x: parse_goals(x, 1))
            
            # Rinominazione finale per DB
            df = df.rename(columns={
                'Date': 'date',
                'Home': 'home_team',
                'Away': 'away_team',
                'Score': 'score'
            })
            
            # Normalizzazione Nomi Squadre
            df['home_team'] = df['home_team'].apply(normalize_team_name)
            df['away_team'] = df['away_team'].apply(normalize_team_name)
            
            # Ritorna tutte le righe (comprese quelle senza score per il calendario)
            return df[['date', 'home_team', 'away_team', 'score', 'home_goals', 'away_goals']]

        except Exception as e:
            print(f"[!] Errore durante lo scraping dei risultati: {e}")
            if 'browser' in locals(): browser.close()
            return None

def get_historical_season_results(season_year):
    """
    Scarica i risultati di una stagione passata da FBref.
    season_year: es. '2022-2023', '2023-2024', '2024-2025'
    """
    # Mapping anno -> ID stagione FBref
    season_ids = {
        '2022-2023': '2022-2023',
        '2023-2024': '2023-2024', 
        '2024-2025': '2024-2025'
    }
    
    if season_year not in season_ids:
        print(f"[!] Stagione {season_year} non supportata")
        return None
    
    url = f"https://fbref.com/en/comps/11/{season_ids[season_year]}/schedule/{season_ids[season_year]}-Serie-A-Scores-and-Fixtures"
    print(f"[*] Scarico risultati stagione {season_year} da: {url}...")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36")
        page = context.new_page()
        
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(3)
            content = page.content()
            browser.close()
            
            html_content = StringIO(content)
            tables = pd.read_html(html_content, flavor='lxml')
            
            results_table = None
            for table in tables:
                if 'Home' in table.columns and 'Score' in table.columns:
                    results_table = table
                    break
            
            if results_table is None:
                print(f"[!] Tabella risultati non trovata per {season_year}")
                return None
            
            # Pulizia
            df = results_table[['Date', 'Home', 'Score', 'Away']].copy()
            df = df[df['Date'].str.contains(r'\d{4}-\d{2}-\d{2}', na=False)]
            
            # Parsing Score
            def parse_goals(score_str, idx):
                try:
                    if pd.isna(score_str) or str(score_str).strip() == "":
                        return None
                    s = str(score_str).replace('–', '-').replace('—', '-')
                    parts = s.split('-')
                    if len(parts) < 2: return None
                    return int(parts[idx].strip())
                except:
                    return None

            df['home_goals'] = df['Score'].apply(lambda x: parse_goals(x, 0))
            df['away_goals'] = df['Score'].apply(lambda x: parse_goals(x, 1))
            
            # Filtra solo match giocati
            df = df[df['home_goals'].notna()].copy()
            
            # Rinominazione
            df = df.rename(columns={
                'Date': 'date',
                'Home': 'home_team',
                'Away': 'away_team',
                'Score': 'score'
            })
            
            # Normalizzazione nomi
            df['home_team'] = df['home_team'].apply(normalize_team_name)
            df['away_team'] = df['away_team'].apply(normalize_team_name)
            
            print(f"[+] Scaricati {len(df)} match per {season_year}")
            return df[['date', 'home_team', 'away_team', 'score', 'home_goals', 'away_goals']]

        except Exception as e:
            print(f"[!] Errore scraping {season_year}: {e}")
            if 'browser' in locals(): browser.close()
            return None

if __name__ == "__main__":
    print("=== FOOTBALL ANALYSIS APP - STEP 1 (PLAYWRIGHT) ===")
    df = get_serie_a_standings()
    
    if df is not None:
        print("\n[+] Dati estratti con successo:")
        print(df.to_string(index=False))
        
        print("\n--- VERIFICA ---")
        print(f"Righe: {len(df)}")
        print(f"Colonne: {list(df.columns)}")
    else:
        print("\n[!] Scraping fallito.")
