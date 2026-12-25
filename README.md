# OTP BOAB — pontualidade quase em tempo real (FR24 + malha)

Painel de pontualidade (OTP15), cobertura e regularidade para os aeroportos do BOAB
(exceto Congonhas): **CGR, CMG, PMG, UDI, UBA, MOC, MAB, STM, CKS e ATM**,
e do ANB: **MCZ, JPA, AJU, JDO e CPV**.

```
 Malha (CSV)  ──►  Supabase (tabela malha)  ◄──  coletor.py (GitHub Actions, a cada 20 min)  ◄──  API Flightradar24
                         │
                         ▼
                 app.py (Streamlit) — painel, lista de voos, upload de malha, créditos
```

## Como funciona

1. **A malha é a base.** Ela vem **automaticamente do SIROS/ANAC** (`/api/voos`, horários em UTC):
   a cada 6 h o coletor baixa ontem, hoje e amanhã e guarda só os voos dos aeroportos monitorados.
   Arquivos CSV de malha continuam aceitos para o que não está no SIROS (ex.: fretamentos de Carajás);
   uma origem nunca apaga a outra, e voos repetidos nas duas não duplicam.
2. **O coletor busca cada movimento poucas vezes**, só depois do horário previsto:
   prog + 40 min → prog + 2 h → prog + 5 h. Busca pelo número do voo, em lotes de até 15.
3. **Se não achar pelo número** (charters com callsign diferente, como os AD957x de Carajás), faz uma
   busca por **aeroporto + companhia** e pega o voo mais próximo do horário.
4. **Status de cada movimento**

   | Status | Significado |
   |---|---|
   | Realizado | Casado com o FR24, com pouso/decolagem registrado |
   | Estimado | Casado, mas o pouso não foi captado; usa o último sinal do FR24 |
   | Buscando | Já passou do horário; aguardando nova tentativa |
   | Sem dado | O FR24 não viu nada naquele aeroporto/sentido (cobertura ADS-B) |
   | Provável cancelamento | O FR24 viu outros voos no aeroporto, mas não este — **confirmar com o aeroporto** |

5. **Calço estimado** = pouso + táxi-in (chegada) ou decolagem − táxi-out (partida).
   Pontual se o calço estimado ficar até 15 min do programado. Os tempos de táxi ficam na aba
   **Configuração** (calibre com o RIMA mensal).

## Créditos (plano Explorer = 30.000/mês)

- O coletor divide o orçamento do mês pelos dias restantes (**cota diária**).
- Ao passar de 80% da cota do dia → **modo econômico** (pula a tentativa de prog+2h e a busca extra por aeroporto).
- Ao atingir a cota → **pausa** até o dia seguinte. O painel continua mostrando o que já foi coletado.
- O parâmetro `creditos_por_item` (padrão 8) é uma estimativa conservadora. Depois de alguns dias, a aba
  **Créditos** mostra o valor real (créditos da API ÷ voos devolvidos) — ajuste o parâmetro com ele.
- Estimativa para os 10 aeroportos (~145 movimentos/dia): ~1.000–1.500 créditos/dia com 8 créditos/voo.
  Se o custo real do Flight Summary light for menor, o Explorer cobre tudo; se não, o modo econômico segura
  o gasto dentro dos 30 mil.

## Instalação (≈ 30 min)

### 1. Supabase
1. Crie um projeto (ou use um existente).
2. **SQL Editor** → cole e rode `sql/schema.sql`.
3. Em **Project Settings → API**, copie a **Project URL** e a **service_role key**.

### 2. Repositório no GitHub
1. Crie um repositório **privado** e suba esta pasta.
2. **Settings → Secrets and variables → Actions → New repository secret**:
   `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `FR24_API_TOKEN`.
3. Aba **Actions** → `coletor-fr24` → **Run workflow** para testar na hora.
   Depois disso ele roda sozinho a cada 20 min, das 06h à 00h (Brasília).
   > Repositório privado tem 2.000 min/mês grátis de Actions; esse agendamento usa ~1.700.

### 3. Painel (Streamlit Community Cloud)
1. Em share.streamlit.io → **Create app** → aponte para o repositório e `app.py`.
2. **Advanced settings → Secrets**: cole o conteúdo de `.streamlit/secrets.toml.example` com seus valores.
3. Defina `APP_PASSWORD` — o painel pede essa senha. Dá também para restringir quem vê o app
   nas configurações de compartilhamento do Streamlit Cloud.

Para rodar localmente:
```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # e preencha
streamlit run app.py
```

### 4. Malha
- **SIROS:** automático (parâmetro `siros_ativo` = 1). Para forçar, use o botão *Sincronizar SIROS agora*
  na aba **Malha**. Se a ANAC bloquear acessos de fora do Brasil, a mensagem aparece no log da coleta.
- **Arquivo (charters):** pelo painel: aba **Malha** → envie os CSVs (o aeroporto é lido do nome do arquivo, ex.: `CKS_W26_...`).
- Ou pela linha de comando: `python carregar_malha.py CKS_W26_20261221.csv`
- **Confirme se os horários do arquivo estão em hora local ou UTC** e marque a opção certa no upload.
- Uma nova versão da malha substitui só os movimentos **futuros ainda não medidos**.

## Testes

```bash
pip install pytest
python -m pytest -q
```
Os testes simulam um dia inteiro em Carajás (21/12) com o arquivo de malha real e voos fictícios:
regulares casados pelo número, charter com callsign alfanumérico casado por aeroporto, pouso não captado,
cancelamento provável, aeroporto sem cobertura, orçamento estourado e recarga de malha.

## Pontos de atenção

- **Regra de armazenamento do FR24:** a resposta bruta (`fr24_bruto`) é apagada após 30 dias. A tabela
  `malha` guarda só os horários derivados e o status — confirme por escrito com o FR24 que isso é aceito.
- **Cancelamento é sempre inferido.** O FR24 só devolve voos que voaram; "provável cancelamento" é um alerta.
- **Janela de busca:** o coletor só olha movimentos das últimas 36 h (`janela_retroativa_h`). Malha carregada
  com datas mais antigas aparece como "fora da coleta" e não entra nos indicadores.
- Se a API recusar o formato de data, o cliente alterna sozinho entre `...Z` e sem `Z`.

## Estrutura

```
app.py                 painel Streamlit
coletor.py             coleta FR24 → Supabase (GitHub Actions)
carregar_malha.py      carga da malha pela linha de comando
otp/config.py          aeroportos, cias e equipamentos (IATA → ICAO)
otp/malha.py           leitura do CSV da malha
otp/siros.py           malha automática pelo SIROS/ANAC
otp/matching.py        regras de casamento e status (funções puras)
otp/fr24.py            cliente da API do Flightradar24
otp/db.py              acesso ao Supabase
sql/schema.sql         tabelas, parâmetros e aeroportos
exemplos/              malha de Carajás (W26)
tests/                 testes offline
```
