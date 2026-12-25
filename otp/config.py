"""Tabelas de referência usadas pelo coletor e pelo painel."""

# Usado só como fallback / testes. A fonte oficial é a tabela `aeroportos` no Supabase.
AEROPORTOS = {
    "CGR": {"icao": "SBCG", "nome": "Campo Grande",  "tz": "America/Campo_Grande", "taxi_out_min": 10, "taxi_in_min": 5},
    "CMG": {"icao": "SBCR", "nome": "Corumbá",       "tz": "America/Campo_Grande", "taxi_out_min": 8,  "taxi_in_min": 4},
    "PMG": {"icao": "SSPP", "nome": "Ponta Porã",    "tz": "America/Campo_Grande", "taxi_out_min": 8,  "taxi_in_min": 4},
    "UDI": {"icao": "SBUL", "nome": "Uberlândia",    "tz": "America/Sao_Paulo",    "taxi_out_min": 10, "taxi_in_min": 5},
    "UBA": {"icao": "SBUR", "nome": "Uberaba",       "tz": "America/Sao_Paulo",    "taxi_out_min": 8,  "taxi_in_min": 4},
    "MOC": {"icao": "SBMK", "nome": "Montes Claros", "tz": "America/Sao_Paulo",    "taxi_out_min": 8,  "taxi_in_min": 4},
    "MAB": {"icao": "SBMA", "nome": "Marabá",        "tz": "America/Belem",        "taxi_out_min": 8,  "taxi_in_min": 4},
    "STM": {"icao": "SBSN", "nome": "Santarém",      "tz": "America/Santarem",     "taxi_out_min": 8,  "taxi_in_min": 4},
    "CKS": {"icao": "SBCJ", "nome": "Carajás",       "tz": "America/Belem",        "taxi_out_min": 8,  "taxi_in_min": 4},
    "ATM": {"icao": "SBHT", "nome": "Altamira",      "tz": "America/Belem",        "taxi_out_min": 8,  "taxi_in_min": 4},
    # ANB
    "MCZ": {"icao": "SBMO", "nome": "Maceió",            "tz": "America/Maceio",    "taxi_out_min": 10, "taxi_in_min": 5},
    "JPA": {"icao": "SBJP", "nome": "João Pessoa",       "tz": "America/Fortaleza", "taxi_out_min": 8,  "taxi_in_min": 4},
    "AJU": {"icao": "SBAR", "nome": "Aracaju",           "tz": "America/Maceio",    "taxi_out_min": 8,  "taxi_in_min": 4},
    "JDO": {"icao": "SBJU", "nome": "Juazeiro do Norte", "tz": "America/Fortaleza", "taxi_out_min": 8,  "taxi_in_min": 4},
    "CPV": {"icao": "SBKG", "nome": "Campina Grande",    "tz": "America/Fortaleza", "taxi_out_min": 8,  "taxi_in_min": 4},
}

# Código IATA da cia (prefixo do número do voo) -> código ICAO (prefixo do callsign / operating_as)
CIAS_ICAO = {
    "AD": "AZU",  # Azul
    "G3": "GLO",  # Gol
    "LA": "TAM",  # LATAM Brasil
    "JJ": "TAM",
    "2Z": "PTB",  # Voepass
    "TP": "TAP",
}

# Equipamento IATA (malha) -> tipo ICAO (FR24). Usado só como desempate no casamento por aeroporto.
EQUIP_ICAO = {
    "32N": "A20N", "320": "A320", "321": "A321", "32Q": "A21N", "319": "A319",
    "295": "E295", "E95": "E195", "195": "E195",
    "738": "B738", "7M8": "B38M", "73G": "B737",
    "AT7": "AT76", "AT5": "AT45", "208": "C208",
}

PONTUAL_MIN = 15  # tolerância do OTP15
