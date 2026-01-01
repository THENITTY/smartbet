import streamlit as st
import pandas as pd
import re
import importlib

# Moduli Interni
import database
import match_crawler
import scraper
import analysis

# Forza il ricaricamento dei moduli per riflettere le modifiche al codice
importlib.reload(database)
importlib.reload(match_crawler)
importlib.reload(scraper)
importlib.reload(analysis)

from database import save_standings, save_match_details, get_stored_standings, get_stored_match, save_results, get_stored_results
from scraper import get_serie_a_standings, get_full_season_results
from match_crawler import get_match_urls, scrape_match_detail
from analysis import calculate_delays, get_suggestions

# Configurazione Pagina
st.set_page_config(
    page_title="Pro Bet Analyzer - Serie A",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS per migliorare l'estetica
st.markdown("""
<style>
    .reportview-container {
        background: #0e1117;
    }
    .main {
        background: #0e1117;
    }
    div.stDataFrame div[data-testid="stTable"] {
        background-color: #161b22;
        border-radius: 10px;
    }
    .stMetric {
        background-color: #1f2937;
        padding: 15px;
        border-radius: 10px;
        border: 1px solid #374151;
    }
</style>
""", unsafe_allow_html=True)

# --- HEADER ---
st.title("⚽ Pro Bet Analyzer")
st.subheader("Serie A Advanced Statistics Dashboard")
st.markdown("---")

# --- SIDEBAR ---
with st.sidebar:
    st.header("⚙️ Configurazione")
    campionato = st.selectbox("Seleziona Lega", ["Serie A (Italia)"])
    st.info("Obiettivo: Trovare discrepanze tra stats reali e quote.")
    
    if st.button("🔄 Forza Aggiornamento Cache All"):
        st.cache_data.clear()
        st.rerun()

# --- DATA LOADING (STEP 1) ---
@st.cache_data(ttl=3600)
def load_standings():
    # Prova a caricare da DB (Supabase)
    df = get_stored_standings()
    if df is not None and not df.empty:
        return df, "DATABASE (☁️ Cloud)"
    
    # Se vuoto o errore, scarica da FBref
    df = get_serie_a_standings()
    if df is not None:
        save_standings(df)
        return df, "SCRAPER (🛰️ Live)"
    
    return None, "ERRORE"

with st.spinner("🚀 Recupero dati classifica in corso..."):
    df_standings, data_source = load_standings()

# --- DATA LOADING (RESULTS & DELAYS) ---
@st.cache_data(ttl=3600)
def load_analysis_data(df_standings):
    # 1. Carica Risultati da DB
    df_res = get_stored_results()
    source = "DATABASE (☁️ Cloud)"
    
    if df_res.empty:
        # Se vuoto, scarica tutto
        df_res = get_full_season_results()
        if df_res is not None:
            save_results(df_res)
            source = "SCRAPER (🛰️ Live)"
    
    # 2. Calcola Ritardi e Suggerimenti
    if df_res is not None and not df_res.empty:
        df_delays = calculate_delays(df_res)
        suggestions = get_suggestions(df_res, df_standings)
        return df_delays, suggestions, source
    return None, [], "ERRORE"

with st.spinner("⏰ Calcolo algoritmi di suggerimento..."):
    df_delays, suggestions, res_source = load_analysis_data(df_standings)

if df_standings is not None:
    st.caption(f"Dati classifica: {data_source} | Dati analisi: {res_source}")

if df_standings is not None:
    # --- SECTION 0: SUGGESTIONS ---
    st.header("🎯 Suggerimenti del Giorno (Value Bets)")
    st.markdown("Basato su ritardi statistici, forza della squadra e calendario.")
    
    if suggestions:
        # Mostriamo fino a 8 suggerimenti
        num_to_show = min(len(suggestions), 8)
        
        # Grid layout: 4 colonne
        cols_per_row = 4
        for row_idx in range((num_to_show + cols_per_row - 1) // cols_per_row):
            cols = st.columns(cols_per_row)
            for col_idx in range(cols_per_row):
                sug_idx = row_idx * cols_per_row + col_idx
                if sug_idx < num_to_show:
                    sug = suggestions[sug_idx]
                    with cols[col_idx]:
                        conf = sug['Confidenza']
                        # Colore basato sulla confidenza
                        if conf >= 75: color = "#10b981" # Green
                        elif conf >= 60: color = "#f59e0b" # Orange
                        else: color = "#6b7280" # Grey
                        
                        st.markdown(f"""
                        <div style="padding: 15px; border-radius: 12px; border: 1px solid {color}; background-color: #0d1117; height: 100%; min-height: 220px; display: flex; flex-direction: column; justify-content: space-between;">
                            <div style="font-size: 0.85em; color: {color}; font-weight: bold; margin-bottom: 5px;">{conf}% CONFIDENCE</div>
                            <div style="font-size: 1.4em; font-weight: bold; color: white;">{sug['Squadra']}</div>
                            <div style="font-size: 1.1em; color: #58a6ff; font-weight: 500; margin: 5px 0;">{sug['Evento']}</div>
                            <div style="font-size: 0.8em; color: #8b949e; line-height: 1.3;"><i>{sug['Motivazioni']}</i></div>
                        </div>
                        """, unsafe_allow_html=True)
                        st.write("") # Spacer per mobile
    else:
        st.info("Nessuna 'Value Bet' ad alta confidenza identificata oggi. I ritardi sono ancora entro i limiti statistici.")
    
    st.markdown("---")
    # --- DEFENSIVE CHECK & AUTO-FIX ---
    required_cols = ['Squad', 'MP', 'GF', 'xG', 'xGA']
    missing_cols = [c for c in required_cols if c not in df_standings.columns]
    
    if missing_cols:
        # Prova a recuperare le colonne se sono solo in minuscolo
        mapping_recovery = {
            'squad': 'Squad', 'mp': 'MP', 'gf': 'GF', 'xg': 'xG', 'xga': 'xGA'
        }
        found_any = False
        for c in df_standings.columns:
            if c.lower() in mapping_recovery:
                df_standings = df_standings.rename(columns={c: mapping_recovery[c.lower()]})
                found_any = True
        
        # Ri-controlla dopo il tentativo di recupero
        missing_cols = [c for c in required_cols if c not in df_standings.columns]
        
        if missing_cols and not found_any:
            st.warning(f"⚠️ Colonne mancanti: {missing_cols}")
            if st.button("🔄 Forza Reset Totale"):
                st.cache_data.clear()
                st.rerun()
            st.stop()

    # Cleaning Numeric Data
    df_display = df_standings.copy()
    for col in ['xG', 'xGA']:
        df_display[col] = pd.to_numeric(df_display[col], errors='coerce').round(2)
    
    df_display['GF'] = pd.to_numeric(df_display['GF'], errors='coerce').fillna(0).astype(int)
    df_display['MP'] = pd.to_numeric(df_display['MP'], errors='coerce').fillna(0).astype(int)
    df_display['xG Diff'] = (df_display['GF'] - df_display['xG']).round(2)

    # --- SECTION 1: STANDINGS ---
    st.header("📊 Analisi Squadre (Over/Under Performance)")
    st.markdown("Identifica chi sta segnando più di quanto dovrebbe (Under xG) o chi è sfortunato.")
    
    # Custom coloring logic
    def color_xg_diff(val):
        color = 'red' if val < -2 else 'green' if val > 2 else 'grey'
        return f'color: {color}'

    st.dataframe(
        df_display.style.map(color_xg_diff, subset=['xG Diff'])
                .highlight_max(axis=0, subset=['GF', 'xG'], color='#065f46')
                .highlight_min(axis=0, subset=['xGA'], color='#991b1b'),
        width="stretch",
        hide_index=True
    )

    # --- SECTION 2: DELAYS ---
    st.markdown("---")
    st.header("⏰ Analisi Ritardi (Stagione Corrente)")
    st.markdown("Evidenzia le squadre che non registrano un esito da molte partite. **Valori > 6-8 indicano un ritardo significativo.**")
    
    if df_delays is not None:
        def highlight_delays(val):
            if isinstance(val, int):
                if val >= 8: return 'background-color: #991b1b; color: white; font-weight: bold'
                if val >= 5: return 'background-color: #7c2d12; color: #fdba74'
            return ''

        st.dataframe(
            df_delays.style.map(highlight_delays, subset=df_delays.columns[1:]),
            width="stretch",
            hide_index=True
        )
        st.caption(f"Dati basati su tutti i risultati stagionali caricati via: {res_source}")
    else:
        st.warning("Dati dei risultati non disponibili per il calcolo dei ritardi.")

    st.markdown("---")

    # --- SECTION 3: MATCH REPORTS (STEP 2) ---
    st.header("🔍 Scouting Match (Arbitri & Falli)")
    st.markdown("Analisi degli **ultimi match disputati in Serie A** per individuare pattern di falli e severità arbitri.")
    
    col_tools, col_empty = st.columns([1, 2])
    with col_tools:
        num_matches = st.slider("Quante partite recenti vuoi analizzare?", 1, 10, 3)
        # Optional: Filter by the currently selected league team
        filter_by_team = st.checkbox(f"Solo match del **{campionato.split('(')[0].strip()}**?")
        
        team_to_filter = None
        if filter_by_team:
            # We need a team name. Since we are in the Serie A context, 
            # let's add a dropdown of teams from the standings
            all_teams = sorted(df_display['Squad'].tolist())
            team_to_filter = st.selectbox("Seleziona Squadra", all_teams)
            
        run_analysis = st.button("🚀 Avvia Scansione Match Reports")

    if run_analysis:
        placeholder = st.empty()
        with placeholder.container():
            info_text = f"Analizzando gli ultimi {num_matches} match"
            if team_to_filter: info_text += f" per il **{team_to_filter}**"
            
            with st.spinner(f"🚀 {info_text}..."):
                # Force refresh of match_crawler to pick up signature changes
                import importlib
                import match_crawler
                importlib.reload(match_crawler)
                from match_crawler import get_match_urls, scrape_match_detail
                
                match_urls = get_match_urls(limit=num_matches, team_filter=team_to_filter)
                
                if not match_urls:
                    st.error("Nessun match recente trovato.")
                else:
                    for i, url in enumerate(match_urls):
                        # Controlla se abbiamo già i dati nel DB
                        stored_data = get_stored_match(url)
                        
                        if stored_data:
                            data = {
                                'url': url,
                                'referee': stored_data['info']['referee'],
                                'fouls': stored_data['fouls']
                            }
                            source_label = "☁️ (da DATABASE)"
                        else:
                            data = scrape_match_detail(url)
                            save_match_details(data)
                            source_label = "🛰️ (LIVE Scraper)"
                        
                        # Clean match title from URL
                        match_name = url.split('/')[-1].replace('-', ' ')
                        date_match = re.search(r"[A-Za-z]+-\d+-\d+", match_name)
                        clean_title = match_name.replace(date_match.group(0), "").strip() if date_match else match_name
                        
                        with st.expander(f"🏟️ MATCH {i+1}: {clean_title.upper()} {source_label}", expanded=(i==0)):
                            c1, c2 = st.columns([1, 2])
                            with c1:
                                st.metric("Arbitro Designato", data['referee'])
                                st.caption("Incrocia questo dato con la media falli della squadra per le Prop Bets.")
                            with c2:
                                if not data['fouls'].empty:
                                    df_f = data['fouls'].copy()
                                    # Handle database column names if necessary
                                    if 'player_name' in df_f.columns:
                                        df_f = df_f.rename(columns={'player_name': 'Player', 'fouls': 'Fouls'})
                                    
                                    df_f['Fouls'] = pd.to_numeric(df_f['Fouls'], errors='coerce').fillna(0).astype(int)
                                    df_f = df_f.sort_values(by='Fouls', ascending=False)
                                    
                                    st.write("**Top Giocatori Fallosi (Match):**")
                                    st.table(df_f[['Player', 'Fouls']].head(6))
                                else:
                                    st.warning("Dati micro-statistici non ancora disponibili per questo report.")
    else:
        st.info("Clicca il pulsante sopra per scaricare i dati dettagliati delle singole partite.")

else:
    st.error("🚨 Errore fatale nel caricamento dati. Verifica la connessione o se FBref ha cambiato layout.")
