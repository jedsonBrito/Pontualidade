-- =====================================================================
-- OTP BOAB — schema Supabase (Postgres)
-- Rode no SQL Editor do Supabase (uma vez).
-- =====================================================================

-- Aeroportos monitorados -------------------------------------------------
create table if not exists aeroportos (
    iata          text primary key,
    icao          text not null unique,
    nome          text not null,
    grupo         text not null default 'BOAB',
    tz            text not null,              -- fuso IANA
    taxi_out_min  int  not null default 10,   -- calço -> decolagem
    taxi_in_min   int  not null default 5,    -- pouso -> calço
    ativo         boolean not null default true
);

insert into aeroportos (iata, icao, nome, tz, taxi_out_min, taxi_in_min) values
    ('CGR', 'SBCG', 'Campo Grande',  'America/Campo_Grande', 10, 5),
    ('CMG', 'SBCR', 'Corumbá',       'America/Campo_Grande',  8, 4),
    ('PMG', 'SSPP', 'Ponta Porã',    'America/Campo_Grande',  8, 4),
    ('UDI', 'SBUL', 'Uberlândia',    'America/Sao_Paulo',    10, 5),
    ('UBA', 'SBUR', 'Uberaba',       'America/Sao_Paulo',     8, 4),
    ('MOC', 'SBMK', 'Montes Claros', 'America/Sao_Paulo',     8, 4),
    ('MAB', 'SBMA', 'Marabá',        'America/Belem',         8, 4),
    ('STM', 'SBSN', 'Santarém',      'America/Santarem',      8, 4),
    ('CKS', 'SBCJ', 'Carajás',       'America/Belem',         8, 4),
    ('ATM', 'SBHT', 'Altamira',      'America/Belem',         8, 4)
on conflict (iata) do nothing;

insert into aeroportos (iata, icao, nome, grupo, tz, taxi_out_min, taxi_in_min) values
    ('MCZ', 'SBMO', 'Maceió',            'ANB', 'America/Maceio',    10, 5),
    ('JPA', 'SBJP', 'João Pessoa',       'ANB', 'America/Fortaleza',  8, 4),
    ('AJU', 'SBAR', 'Aracaju',           'ANB', 'America/Maceio',     8, 4),
    ('JDO', 'SBJU', 'Juazeiro do Norte', 'ANB', 'America/Fortaleza',  8, 4),
    ('CPV', 'SBKG', 'Campina Grande',    'ANB', 'America/Fortaleza',  8, 4)
on conflict (iata) do nothing;

-- Malha programada (um registro por movimento) + resultado do casamento --
create table if not exists malha (
    id                 bigint generated always as identity primary key,
    aeroporto          text not null references aeroportos(iata),
    data_op            date not null,          -- data da malha (como veio no arquivo)
    n_voo              text not null,          -- ex.: AD4800
    cia_iata           text,
    cia_nome           text,
    tipo_voo           text,                   -- J regular, C charter, ...
    arr_dep            char(1) not null check (arr_dep in ('A','D')),
    hora_prog          text not null,          -- HH:MM como veio no arquivo
    prog_utc           timestamptz not null,   -- horário programado em UTC
    orig_dest          text,
    escala             text,
    equipamento        text,
    assentos           int,
    arquivo            text,
    carregado_em       timestamptz not null default now(),

    -- resultado
    status             text not null default 'programado'
                       check (status in ('programado','buscando','realizado','estimado',
                                         'sem_dado','provavel_cancelado')),
    tentativas         int  not null default 0,
    proxima_tentativa  timestamptz,
    fr24_id            text,
    match_metodo       text,                   -- numero | aeroporto | id
    evento_utc         timestamptz,            -- decolagem (D) ou pouso (A)
    evento_qualidade   text,                   -- real | estimado
    calco_est_utc      timestamptz,            -- calço estimado = evento ± táxi
    atraso_min         int,
    pontual            boolean,                -- atraso <= 15 min
    registro           text,
    callsign           text,
    atualizado_em      timestamptz not null default now(),

    unique (aeroporto, data_op, n_voo, arr_dep, hora_prog)
);
create index if not exists malha_fila_idx on malha (status, prog_utc);
create index if not exists malha_data_idx on malha (data_op, aeroporto);

-- Resposta bruta do FR24 (apagar após 30 dias — regra de armazenamento) --
create table if not exists fr24_bruto (
    fr24_id      text primary key,
    payload      jsonb not null,
    recebido_em  timestamptz not null default now()
);

-- Log de cada execução do coletor ----------------------------------------
create table if not exists coleta_log (
    id                      bigint generated always as identity primary key,
    executado_em            timestamptz not null default now(),
    modo                    text,          -- normal | economico | pausado
    chamadas                int  default 0,
    itens                   int  default 0,
    creditos_estimados      int  default 0,
    creditos_api_30d        int,
    movimentos_processados  int  default 0,
    mensagem                text
);

-- Parâmetros editáveis pelo painel ---------------------------------------
create table if not exists parametros (
    chave  text primary key,
    valor  text not null,
    descricao text
);
insert into parametros (chave, valor, descricao) values
    ('orcamento_mensal',   '30000', 'Créditos do plano por mês (Explorer = 30000)'),
    ('creditos_por_item',  '8',     'Créditos estimados por voo devolvido (ajuste com o consumo real)'),
    ('janela_retroativa_h','36',    'Até quantas horas para trás o coletor ainda busca voos'),
    ('limite_economico',   '0.8',   'Fração da cota diária a partir da qual entra o modo econômico'),
    ('siros_ativo',        '1',     '1 = malha automática pelo SIROS/ANAC; 0 = só arquivos'),
    ('siros_ultima_sync',  '',      'Preenchido pelo coletor')
on conflict (chave) do nothing;

-- Segurança: RLS ligado e sem políticas = só a service_role acessa.
-- (O coletor e o Streamlit rodam no servidor com a service_role key.)
alter table aeroportos enable row level security;
alter table malha      enable row level security;
alter table fr24_bruto enable row level security;
alter table coleta_log enable row level security;
alter table parametros enable row level security;
