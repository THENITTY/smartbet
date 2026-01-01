import pandas as pd
from playwright.sync_api import sync_playwright
from io import StringIO
import time
import re

def get_match_urls(limit=5, team_filter=None):
    """
    Fetches the latest match report URLs from the Serie A fixtures page.
    If team_filter is provided (string), only returns matches for that team.
    """
    url = "https://fbref.com/en/comps/11/schedule/Serie-A-Scores-and-Fixtures"
    print(f"[*] Recupero link delle partite da: {url} (Filter: {team_filter})...")
    
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1280, 'height': 800}
        )
        page = context.new_page()
        
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=90000)
            time.sleep(5)
        except Exception as e:
            print(f"[!] Errore nel caricamento pagina Fixtures: {e}")
            browser.close()
            return []
            
        print("[*] Ricerca link (Match Report)...")
        all_links = page.query_selector_all('a')
        match_links = []
        for link in all_links:
            try:
                href = link.get_attribute('href')
                text = link.inner_text()
                if href and '/matches/' in href and ('Match Report' in text or 'Report' in text):
                    # For filtering, we might need the match title or surrounding context
                    # But the URL itself usually contains team names: /matches/ID/Team1-Team2-Date
                    match_links.append(href)
            except:
                continue
        
        browser.close()
        
        # Convert relative to absolute URLs
        base_url = "https://fbref.com"
        full_urls = [base_url + murl for murl in match_links if murl and murl.startswith('/')]
        
        # Reverse to get LATEST matches first (FBref lists MW1 to MW38)
        full_urls.reverse()
        
        # Unique URLs
        unique_urls = list(dict.fromkeys(full_urls))
        
        if team_filter:
            filtered_urls = []
            for murl in unique_urls:
                # FBref URLs look like: .../matches/hash/Team-A-Team-B-Date-Serie-A
                # We normalize both for comparison
                slug = murl.split('/')[-1].replace('-', ' ').lower()
                if team_filter.lower() in slug:
                    filtered_urls.append(murl)
            return filtered_urls[:limit]
            
        return unique_urls[:limit]

def scrape_match_detail(match_url):
    """
    Scrapes referee and player stats from a single match report.
    """
    print(f"[*] Analizzando match: {match_url}...")
    
    referee = "N/A"
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        # Use a more complete context
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={'width': 1280, 'height': 800}
        )
        page = context.new_page()
        
        try:
            page.goto(match_url, wait_until="domcontentloaded", timeout=60000)
            # Sleep to allow for dynamic tables to be added to DOM
            time.sleep(3)
            
            # 1. Estrazione Arbitro
            officials_text = page.inner_text("body")
            ref_match = re.search(r"Officials:\s*([^\(]+)\(Referee\)", officials_text)
            if ref_match:
                referee = ref_match.group(1).strip()
            
            print(f"    [+] Arbitro trovato: {referee}")

            # 2. Estrazione Tabelle (Falli e Tiri)
            content = page.content()
            html_content = StringIO(content)
            # Use lxml for robustness
            tables = pd.read_html(html_content, flavor='lxml')
        except Exception as e:
            print(f"    [!] Errore durante l'analisi del match: {e}")
            tables = []
        finally:
            browser.close()
        
        fouls_data = []
        for table in tables:
            # Flatten multi-index if needed
            if isinstance(table.columns, pd.MultiIndex):
                table.columns = [' '.join(map(str, col)).strip() for col in table.columns.values]
            
            cols_str = ' '.join(map(str, table.columns)).upper()
            
            # Check for Miscellaneous Stats table (usually contains 'Fls')
            if 'FLS' in cols_str and any(x in cols_str for x in ['SQUAD', 'PLAYER']):
                # Clean and identify player/team fouls
                # Usually columns are 'Player', 'Fls'
                player_col = next((c for c in table.columns if 'Player' in c), None)
                fouls_col = next((c for c in table.columns if 'Fls' in c), None)
                
                if player_col and fouls_col:
                    temp_df = table[[player_col, fouls_col]].copy()
                    temp_df.columns = ['Player', 'Fouls']
                    # Use .loc to avoid warnings
                    temp_df = temp_df.dropna(subset=['Player'])
                    # Filter out summary rows (like "16 Players") and header repeats
                    temp_df = temp_df[~temp_df['Player'].str.contains('Players', na=False)]
                    temp_df = temp_df[temp_df['Player'] != 'Player']
                    temp_df = temp_df[temp_df['Player'] != 'Total']
                    
                    fouls_data.append(temp_df)

        browser.close()
        
        # Combine home/away fouls if found
        combined_fouls = pd.concat(fouls_data).drop_duplicates() if fouls_data else pd.DataFrame()
        
        return {
            'url': match_url,
            'referee': referee,
            'fouls': combined_fouls
        }

if __name__ == "__main__":
    print("=== FOOTBALL ANALYSIS APP - STEP 2 TEST ===")
    urls = get_match_urls(limit=2)
    
    if not urls:
        print("[!] Nessun URL trovato.")
    else:
        for url in urls:
            data = scrape_match_detail(url)
            print(f"\nMatch Detail for: {data['url']}")
            print(f"Referee: {data['referee']}")
            print("Top Players by Fouls:")
            if not data['fouls'].empty:
                # Convert fouls to numeric for sorting
                data['fouls']['Fouls'] = pd.to_numeric(data['fouls']['Fouls'], errors='coerce')
                print(data['fouls'].sort_values(by='Fouls', ascending=False).head(5).to_string(index=False))
            else:
                print("No fouls data found.")
            print("-" * 30)
            # Sleep to be polite
            time.sleep(2)
