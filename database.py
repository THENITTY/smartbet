import os
from supabase import create_client, Client
from dotenv import load_dotenv
import pandas as pd
from datetime import datetime
import hashlib

# Caricamento variabili d'ambiente
load_dotenv()

url: str = os.environ.get("SUPABASE_URL")
key: str = os.environ.get("SUPABASE_KEY")

if not url or not key:
    raise ValueError("SUPABASE_URL e SUPABASE_KEY devono essere impostati nel file .env")

supabase: Client = create_client(url, key)

def get_match_id(url: str) -> str:
    """Genera un ID univoco basato sull'URL del match."""
    return hashlib.md5(url.encode()).hexdigest()

def save_standings(df: pd.DataFrame, league_name: str = "Serie A"):
    """Salva o aggiorna la classifica in Supabase."""
    print(f"[*] Inizio salvataggio classifica per {league_name}...")
    
    # Definiamo le colonne ESATTE che ci aspettiamo nel DB (minuscole)
    allowed_columns = ['squad', 'mp', 'gf', 'xg', 'xga', 'league', 'updated_at']
    
    data = df.to_dict(orient='records')
    for i, row in enumerate(data):
        # 1. Converti chiavi in minuscolo
        clean_row = {str(k).lower(): v for k, v in row.items()}
        
        # 2. Aggiungi metadati
        clean_row['league'] = league_name
        clean_row['updated_at'] = datetime.now().isoformat()
        
        # 3. Filtra: tieni solo le colonne presenti nella tabella SQL
        final_row = {k: v for k, v in clean_row.items() if k in allowed_columns}
        
        if i == 0:
            print(f"[*] DEBUG - Primo record inviato: {list(final_row.keys())}")
        
        try:
            supabase.table("standings").upsert(final_row, on_conflict="squad,league").execute()
        except Exception as e:
            print(f"[!] Errore alla riga {i} ({final_row.get('squad')}): {e}")
            raise e
    print("[+] Salvataggio completato.")

def save_match_details(match_data: dict):
    """Salva i dettagli di un match e i falli dei giocatori in modo robusto."""
    match_url = match_data['url']
    m_id = get_match_id(match_url)
    
    # 1. Salva Meta-dati Match
    allowed_match_cols = ["id", "url", "referee", "scraped_at"]
    full_match_row = {
        "id": m_id,
        "url": match_url,
        "referee": match_data['referee'],
        "scraped_at": datetime.now().isoformat()
    }
    match_row = {k: v for k, v in full_match_row.items() if k in allowed_match_cols}
    supabase.table("matches").upsert(match_row).execute()
    
    # 2. Salva Falli Giocatori
    allowed_foul_cols = ["match_id", "player_name", "fouls"]
    fouls_df = match_data['fouls']
    
    if not fouls_df.empty:
        fouls_records = []
        for _, row in fouls_df.iterrows():
            foul_row = {
                "match_id": m_id,
                "player_name": row.get('Player'),
                "fouls": int(row.get('Fouls', 0))
            }
            # Filtro per sicurezza
            clean_foul = {k: v for k, v in foul_row.items() if k in allowed_foul_cols}
            fouls_records.append(clean_foul)
        
        # Upsert per i falli
        supabase.table("player_fouls").upsert(fouls_records, on_conflict="match_id,player_name").execute()
    print(f"[+] Match e {len(fouls_df)} record falli salvati su Supabase.")

def get_stored_standings(league_name: str = "Serie A"):
    """Recupera la classifica salvata e ripristina i nomi colonne originali (robusto)."""
    try:
        response = supabase.table("standings").select("*").eq("league", league_name).execute()
        if not response.data:
            return pd.DataFrame()
        
        df = pd.DataFrame(response.data)
        print(f"[*] DB Standings - Colonne prima del mapping: {list(df.columns)}")
        
        # Mapping desiderato (Minuscolo nel DB -> Formato richiesto dall'App)
        mapping = {
            'squad': 'Squad',
            'mp': 'MP',
            'gf': 'GF',
            'xg': 'xG',
            'xga': 'xGA'
        }
        
        # Rinominazione esplicita
        new_cols = {}
        for c in df.columns:
            if c.lower() in mapping:
                new_cols[c] = mapping[c.lower()]
        
        df = df.rename(columns=new_cols)
        print(f"[*] DB Standings - Colonne dopo il mapping: {list(df.columns)}")
        
        # Verifica colonne essenziali (Squad è il minimo)
        if 'Squad' not in df.columns:
            print("[!] Colonna Squad non trovata dopo il mapping!")
            return pd.DataFrame()
            
        return df
    except Exception as e:
        print(f"[!] Errore recupero standings: {e}")
        return pd.DataFrame()

def get_stored_match(match_url: str):
    """Recupera i dettagli di un match salvato e normalizza i nomi colonne."""
    m_id = get_match_id(match_url)
    
    # Info match
    match_res = supabase.table("matches").select("*").eq("id", m_id).execute()
    if not match_res.data:
        return None
    
    # Falli
    fouls_res = supabase.table("player_fouls").select("*").eq("match_id", m_id).execute()
    df_fouls = pd.DataFrame(fouls_res.data)
    
    if not df_fouls.empty:
        # Mapping case-insensitive per i falli
        f_mapping = {'player_name': 'Player', 'fouls': 'Fouls'}
        f_new_cols = {}
        for col in df_fouls.columns:
            l_col = col.lower()
            if l_col in f_mapping:
                f_new_cols[col] = f_mapping[l_col]
        df_fouls = df_fouls.rename(columns=f_new_cols)
    
    return {
        "info": match_res.data[0],
        "fouls": df_fouls
    }

def save_results(df: pd.DataFrame, league_name: str = "Serie A"):
    """Salva i risultati delle partite in modo robusto."""
    print(f"[*] Salvataggio risultati per {league_name}...")
    allowed_cols = ['date', 'home_team', 'away_team', 'score', 'home_goals', 'away_goals', 'league']
    
    data = df.to_dict(orient='records')
    for i, row in enumerate(data):
        clean_row = {str(k).lower().replace(' ', '_'): v for k, v in row.items()}
        clean_row['league'] = league_name
        
        # Filtro colonne
        final_row = {k: v for k, v in clean_row.items() if k in allowed_cols}
        
        try:
            supabase.table("results").upsert(final_row, on_conflict="date,home_team,away_team").execute()
        except Exception as e:
            print(f"[!] Errore salvataggio risultato riga {i}: {e}")
    print(f"[+] {len(data)} risultati processati.")

def get_stored_results(league_name: str = "Serie A"):
    """Recupera tutti i risultati salvati per una lega."""
    try:
        response = supabase.table("results").select("*").eq("league", league_name).order("date", desc=True).execute()
        return pd.DataFrame(response.data)
    except Exception as e:
        print(f"[!] Errore recupero risultati: {e}")
        return pd.DataFrame()

if __name__ == "__main__":
    print("[*] Test connessione Supabase...")
    try:
        # Test semplice: prova a leggere una tabella
        res = supabase.table("standings").select("count", count="exact").limit(1).execute()
        print(f"[+] Connessione riuscita! Righe in standings: {res.count}")
    except Exception as e:
        print(f"[!] Errore connessione: {e}")
