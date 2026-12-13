# Meu signo me odeia — publicação automática

Gera as frases, monta os cards, agenda e publica no Instagram sem ninguém
abrir o app. Roda no GitHub Actions, então não depende do seu computador
estar ligado.

## O que acontece sozinho

| Quando | O quê |
| --- | --- |
| Todo sábado | Calcula o céu de cada dia da semana seguinte, gera as dicas ancoradas nele, reprova as fora de tom e desenha os cards |
| De hora em hora | Publica o item da fila cuja hora chegou |
| Dia 5 de cada mês | Renova o token do Instagram antes que ele vença |

Os horários de publicação saem do `config.json`: hoje, segunda, quarta,
sexta e domingo às 19:10 de Brasília.

## As dicas são da semana, não genéricas

Cada post é uma orientação para aquele dia, ancorada no céu real. O
`scripts/ceu.py` calcula com a Swiss Ephemeris — sem internet e sem serviço
de terceiro — o signo do Sol, a Lua do dia e sua fase, os planetas
retrógrados e os ingressos e mudanças de direção que caem naquela data. Esse
resumo entra no prompt, e é ele que faz a frase ser daquela semana.

Para ver o céu de qualquer semana:

```bash
python scripts/ceu.py            # a partir de hoje
python scripts/ceu.py 2027-03-01
```

O formato é ordem debochada, não conselho: "Mercúrio retrógrado: antes de
mandar o textão, leia em voz alta". Isso é deliberado — o design system do
Decano proíbe prometer acerto de previsão, e orientação em tom sério
aproxima a conta de terreno que a sua restrição de marca manda evitar. A
dica diz o que costuma acontecer e o que fazer; não promete resultado.

## Configurar (uma vez, cerca de 40 minutos)

### 1. A conta do Instagram

Tem que ser Creator ou Business — conta pessoal não tem acesso à API.
No app: Configurações › Conta › Mudar para conta profissional. Depois
vincule a uma página do Facebook (pode ser uma página vazia, criada só
para isso).

### 2. O app no Facebook Developers

Em developers.facebook.com, crie um app do tipo Business e adicione o
produto Instagram. Dali você tira:

- **IG_USER_ID** — o id da conta profissional
- **IG_ACCESS_TOKEN** — um token de longa duração, com as permissões
  `instagram_basic` e `instagram_content_publish`
- **FB_APP_ID** e **FB_APP_SECRET** — do painel do app

### 3. O repositório

Suba esta pasta num repositório **público**. Precisa ser público porque a
API do Instagram não aceita upload de imagem: ela busca por URL, e é o
GitHub que serve os cards. O código e os cards ficam visíveis; as chaves
não, porque moram em Secrets.

Em Settings › Secrets and variables › Actions, crie:

| Secret | Para quê |
| --- | --- |
| `ANTHROPIC_API_KEY` | gerar as frases |
| `IG_USER_ID` | publicar |
| `IG_ACCESS_TOKEN` | publicar |
| `FB_APP_ID` | renovar o token |
| `FB_APP_SECRET` | renovar o token |
| `GH_PAT` | opcional: deixa a renovação do token ser automática |

Sem o `GH_PAT`, a renovação não consegue salvar o token novo e abre uma
issue pedindo que você troque na mão. Com ele, não precisa tocar em nada.

Em Settings › Actions › General, marque "Read and write permissions" para
o workflow conseguir salvar a fila de volta.

### 4. Ajuste o config.json

Troque `usuario_github` e `repositorio_github` pelos seus. É daí que sai a
URL da imagem — se estiver errado, a publicação falha.

### 5. Primeiro teste

Na aba Actions, rode "Abastecer a fila" na mão e veja se o `fila.json`
cresce. Depois rode "Publicar". A fila já vem com seis posts prontos, então
dá para testar a publicação antes mesmo de gerar frase nova.

## O filtro de tom

Como ninguém lê as frases antes de irem ao ar, `scripts/filtro_tom.py`
descarta automaticamente o que não está no registro da conta:

- mais de 90 caracteres
- sem exatamente uma marcação `{em chaves}`
- escreve o nome do signo, que já está grande no card
- palavra de autoajuda ou misticismo (universo, energia, jornada, cura…)
- emoji, hashtag ou reticências
- não usa nenhuma alavanca de comédia: sem número, sem fala, sem queda
- abertura repetida em relação às últimas frases, que é o que faz a conta
  ficar previsível
- nome de signo usado como vocativo ("Escorpião, essa semana você..."), que
  é redundante com o card; nomear um signo só passa como posição de planeta
  ("Lua cheia em Gêmeos")

O que for reprovado aparece no log do workflow. Se muita coisa cair,
o editorial é que precisa de ajuste, não o filtro.

## Mexer no conteúdo

- **`editorial.md`** — vai inteiro dentro do prompt. É aqui que você muda o
  tom, e é o arquivo que mais importa. Os exemplos aprovados e reprovados no
  fim fazem mais diferença que as regras.
- **`config.json`** — dias, horário, temas, tamanho da fila, modelo.
- **`fila.json`** — o calendário. Dá para editar à mão: trocar uma frase,
  mudar uma data, apagar um item. Se mudar a frase, apague o PNG
  correspondente em `cards/` para ele ser redesenhado.

## Rodar na sua máquina

```bash
pip install -r requirements.txt
playwright install chromium

python scripts/gerar_frases.py      # precisa de ANTHROPIC_API_KEY
python scripts/gerar_cards.py
PUBLICAR_DE_VERDADE=0 python scripts/publicar.py   # ensaio, não posta
```

## Limites que valem saber

- A API aceita 25 publicações por 24 horas. Você usa 4 por semana.
- Se o agendador ficar fora do ar e vários posts vencerem juntos, só o mais
  recente vai ao ar e o resto é marcado como pulado. Publicar em rajada
  queima alcance.
- O cron do GitHub Actions não é pontual: pode atrasar alguns minutos em
  horário de pico. Para um post de humor isso não muda nada.
- Conteúdo 100% automático tende a ficar previsível com o tempo. O filtro
  de abertura repetida ajuda, mas não substitui você entrar uma vez por
  semana com um post reagindo a algo do momento.
