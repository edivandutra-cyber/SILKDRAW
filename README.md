# SilkDraw — Editor Vetorial Nativo (Python + Qt)

Um protótipo funcional de programa nativo para Windows e Linux, inspirado no fluxo de trabalho do CorelDRAW, feito em **Python com PySide6 (Qt)**.

> Importante: este é o **começo** de um editor vetorial (MVP), não um clone completo do CorelDRAW. A ideia é ter uma base real para evoluir: desenhar, selecionar, transformar e exportar.

## O que já funciona

- Janela nativa com menus **Arquivo / Editar / Ver / Ajuda** e barra superior **só com ícones** (novo, abrir, salvar, desfazer, refazer, duplicar, excluir, zoom — o nome aparece no tooltip)
- Página **A4 retrato** (padrão ao iniciar/Novo), sempre **encaixada com margem** ao abrir, com grade de pontos e **réguas em cm** em cima e à esquerda (visual uniforme com o tema, marcas limpas adaptáveis ao zoom e marcador da posição do cursor, padrão CorelDRAW)
- Ferramentas (ícones na barra à esquerda; o nome aparece no tooltip ao passar o mouse):
  - **Selecionar** — clique simples seleciona só o objeto clicado (mesmo com vários selecionados), Shift+clique (vários), arrastar um selecionado move a seleção inteira, **Ctrl+arrastar restringe ao eixo horizontal/vertical com encaixe nas guias**, botão direito durante o arraste copia, **arrastar no vazio para selecionar vários objetos (retângulo de seleção)** e **Alt+arrastar para mover só o objeto clicado**
  - **Mão** — rolar a tela arrastando
  - **Retângulo**, **Elipse** (opções **Elipse / Torta / Arco** na barra de posição, ao lado do campo **Rot.**), **Polígono** (agrupado ao Retângulo), **Linha**, **Caneta Bézier**, **Traço livre**
  - **Rotação** — o campo **Rot.** fica na barra de posição **embaixo** do controle de arredondamento da Forma (F10), e as opções da Elipse (Elipse/Torta/Arco) ficam ao lado dele
- **Caneta Bézier**: clique para adicionar pontos e arraste para puxar as alças das curvas; clique no primeiro ponto para fechar o caminho; Esc/Enter termina. **Duplo clique** num caminho abre a edição de nós (arraste pontos e alças; Esc/Enter ou clique fora termina)
- **Fonte na linha do menu “Arquivo”**: seleção de **fonte** (família e tamanho), **espessura do contorno** (em tempo real) e **tipo de contorno** (contínua, tracejada, pontilhada, traço-ponto, traço-ponto-ponto ou sem contorno) — aplicada à seleção (textos ou contornos) ou como padrão dos próximos objetos; a barra de ferramentas da esquerda começa abaixo dessa linha
- **Ferramentas inteligentes (Preenchimento e Desenho Inteligente):** ao ativar a ferramenta, uma caixinha flutuante compacta só com ícones aparece acima da área de desenho, com os seletores de cor de preenchimento e de contorno (estilo CorelDRAW), incluindo opção Sem cor no botão direito; o grafo planar do Preenchimento Inteligente usa varredura espacial e cache, ficando rápido em desenhos com muitos objetos
- **Tela de boas-vindas refinada:** cabeçalho em cartão com identidade e versão, cartão de documentos recentes com miniaturas e dados do arquivo, ações com ícones de linha preta, atalhos úteis e estado vazio orientado, no tema claro
- **Miniaturas de arquivos .sdr e do CorelDRAW (.cdr/.cmx) nas pastas (Windows e Linux):** o thumbnailer do Linux também gera miniaturas dos arquivos CorelDRAW usando a prévia embutida no próprio CDR (inclusive os CDR antigos RIFF), sem precisar abrir o arquivo; o instalador Windows associa a extensão `.sdr` ao SilkDraw (duplo clique abre direto no desenho) e registra o provedor de miniaturas `SilkDrawThumb.dll` no Windows Explorer; no Linux o pacote instala o aplicativo em `/usr/lib/silkdraw` e o thumbnailer em `/usr/share/thumbnailers`, funcionando também dentro do sandbox do Nemo/Cinnamon (que monta apenas `/usr`), com limpeza automática de falhas antigas de miniatura; cada arquivo salvo guarda uma prévia PNG embutida (antes de `items`, para leitura rápida no Windows) e grava o cache do freedesktop, então as miniaturas aparecem na pasta e na tela de boas-vindas mesmo para arquivos antigos, que são convertidos na primeira abertura/salvamento
- **Estilo padrão das formas novas:** sem preenchimento e contorno preto de **2,00 px** (como no CorelDRAW)
- **Paleta de cores em faixa única antes das Propriedades** (estilo CorelDRAW): uma coluna com setas ▲/▼ para rolar a sequência padrão de cores; a primeira posição fixa é **sem cor**. Clique = preenchimento, botão direito = contorno. Ao apontar para uma cor, o tooltip mostra **apenas o nome dela**
- **Barra inferior de cores utilizadas**: cada cor usada vai aparecendo em quadradinhos clicáveis (primeira posição = sem cor; clique = preenchimento, botão direito = contorno)
- **Várias páginas**: as páginas aparecem em **abas em sequência numa barra fina na parte inferior da área de desenho** (estilo CorelDRAW), sem caixa de seleção, com clique para trocar, arrastar para reordenar e duplo clique para editar; a barra traz ainda os ícones de **fechar**, **editar**, **adicionar**, **remover** e **renomear** página (além do diálogo completo de nome, tamanho em mm, orientação e predefinições A4/Carta); cada página tem seus próprios objetos e a exportação é da página atual
- **Criar calendário** (ícone na barra ao lado de Símbolos, ou Layout > Criar calendário...): gera calendário vetorial na página atual, estilo CorelDRAW, com ano, mês inicial, 1 a 12 meses, início da semana (domingo ou segunda-feira), fonte, cores independentes para meses, ano e semanas, números das semanas e destaque dos feriados nacionais brasileiros com legenda de datas e nomes; o diálogo lista os feriados do período e o resultado sai como grupo editável e desfazível com Ctrl+Z
- **Tabela** (agrupada ao ícone Texto na barra esquerda): arraste na página para definir a área e escolha linhas, colunas, largura, altura, fonte e primeira linha como cabeçalho; a tabela nasce como grupo vetorial editável, com edição de células pela ferramenta Tabela (ou Texto), navegação por Tab/Shift+Tab e desfazer com Ctrl+Z
- **Texto no caminho:** ao selecionar um texto ajustado ao caminho, uma caixinha flutuante só com ícones aparece acima do caminho, com **Manter legível** (não inverte de cabeça para baixo), **Inverter sentido**, **Alinhar embaixo** (centraliza o texto na parte inferior do caminho já legível) e **Por fora do arco** (coloca o texto centralizado do lado externo do caminho, legível); os controles antigos que ficavam sobrepostos na barra de formatação foram removidos, o ícone de Opções fica apenas no menu Texto e a caixinha deixa de aparecer quando o caminho é excluído ou o texto é separado
- **Visualização de impressão:** abre em 100% com a página inteira enquadrada em retrato e em paisagem, reenquadra ao maximizar/redimensionar mantendo o mesmo critério da página principal; a caixa de seleção/alças da prévia só aparece quando há objeto selecionado na página principal ou quando você clica diretamente em um objeto na prévia; a opção **Imprimir separações CMYK (4 chapas)** mostra as chapas separadas Ciano, Magenta, Amarelo e Preto na própria visualização (com abas para alternar entre elas) e gera as quatro chapas em páginas separadas na impressão, e traz o seletor **Página: Retrato / Paisagem** com texto completo e sem cortes para mudar a orientação da página atual do documento, abas de todas as páginas na parte inferior (incluindo separações CMYK), botão para remover a página atual da visualização, impressão de todas as páginas e opção **Marcas de registro** ativável/desativável, aplicada automaticamente a todas as páginas para encaixe perfeito
- **Barra de cores:** inclui **Preto 100% de todas as cores** (preto de registro/composto, Ciano+Magenta+Amarelo+Preto a 100%, RGB preto puro `#000000`, mais escuro que o preto comum K100 exibido como cinza-grafite `#1a1a1a`), fixo logo abaixo de "Sem cor" e também no final da paleta rolável; o Preto comum continua saindo **100% preto (K100) na impressão** (RGB, escala de cinza e chapa K), mesmo aparecendo cinza-grafite na tela; "Sem cor" continua fixo na primeira posição e cores só entram na barra de utilizadas quando escolhidas pelo usuário
- **Réguas:** fundo uniforme com o tema claro (sem destaque branco sobre a página), marcações discretas sem excesso de tracinhos, números pretos, valores negativos à esquerda/acima da página e numeração de 5 em 5 cm no zoom padrão
- **Escanear documento** (ícone de scanner na barra ao lado de **Visualização de impressão**, ou Arquivo > Escanear documento...): detecta os scanners pelo SANE (`scanimage`) **em segundo plano, sem travar a janela**, consulta as opções do equipamento, oferece a escolha da **resolução em DPI** (padrão **300 DPI**, com opções até a máxima do scanner) e usa a **maior profundidade de cor** suportada (48 bits quando disponível), em PNG sem perdas e com compressão com perdas do dispositivo desativada quando suportada; a imagem entra centralizada na página atual no tamanho físico do DPI digitalizado, como bitmap editável e desfazível, preservando todos os pixels originais
- **Compatibilidade com CorelDRAW (.cdr/.cmx):** em Arquivo > Abrir ou Arquivo > Importar CorelDRAW (CDR)... o SilkDraw converte os arquivos do CorelDRAW em objetos vetoriais editáveis por página (curvas Bézier, textos, imagens e degradês), preservando o tamanho das páginas, com desfazer; usa o conversor nativo libcdr incluído no Linux (com conversão em segundo plano e janela de progresso) e recorre a LibreOffice/Inkscape quando instalados; a importação corrige quebras de linha de formatação do libcdr nos textos, escala/condensa textos que passariam da página, inverte/rotaciona imagens conforme a transformação SVG, converte bitmaps para PNG compacto, evita SVGs gigantes extraindo imagens grandes reduzidas para até 4096 px e enquadra automaticamente páginas cujo conteúdo veio todo fora da folha; ao abrir, o SilkDraw identifica as fontes usadas no CDR que não estão instaladas e mostra uma janela **Fontes ausentes** listando cada uma, como no CorelDRAW
- **PDF editável de ida e volta (estilo CorelDRAW):** ao exportar em PDF, o SilkDraw grava o desenho normalmente (vetores, imagens e página no tamanho exato) e embute os dados editáveis da página no próprio PDF; ao importar esse PDF de volta em **Arquivo > Importar PDF...**, os objetos são reconstruídos como vetores, textos, imagens, efeitos, grupos e guias editáveis, em vez de uma imagem achatada — prontos para mover, redimensionar, alterar cores, editar nós e desfazer/refazer. PDFs de outros programas continuam sendo importados com alta fidelidade como imagem
- **Importar/colar imagens com fidelidade total (estilo CorelDRAW):** a imagem mantém a resolução, as cores e os pixels originais ao ser redimensionada, movida, girada, recortada, salva e reaberta; o redimensionamento é apenas geométrico (sem reamostrar o bitmap na memória), e exportação, PDF e impressão usam os pixels nativos com interpolação de alta qualidade, sem perda de nitidez nem aspecto tremido
- **Rastrear bitmap (PowerTRACE):** janela no estilo CorelDRAW PowerTRACE com visualização **Antes e depois** (ou Original/Rastreado), zoom e mão, abas **Configurações / Cores / Ajustes**, **Tipo de traço** (Contorno/Linha central), **Tipo de imagem** (Imagem de alta/baixa qualidade, Logotipo, Logotipo detalhado, Clipart, Linha artística, Rastreio rápido, Ilustração técnica, Desenho de linha, Tons de cinza, Preto e branco, Cores, Alta fidelidade, Detalhes e Personalizado), controles de **Detalhe**, **Suavização** e **Suavidade do canto**, remoção de **Cor do fundo** automática ou especificada por conta-gotas, opções **Mesclar adjacente**, **Remover sobreposição**, **Agrupar por cor** e **Excluir original**, estatísticas de Curvas/Nós/Cores, estimativa de tempo, Redefinir/Desfazer/Refazer e botão Opções; o processamento roda em segundo plano com núcleo nativo acelerado (C++) para Linux x64 e Windows x64 (incluindo Linha central por esqueletização e Remover sobreposição por recorte geométrico), com fallback Python, preservando cores chapadas/predominantes e contornos limpos, além de cache expandido de contornos/resultados/prévia para manter a interface fluida; o resultado são curvas Bézier editáveis por região/cor, com furos preservados e agrupamento opcional, e a imagem original permanece por baixo do rastreio por padrão (como no CorelDRAW); a aplicação do rastreio, a seleção e a manipulação de grupos com milhares de curvas foram otimizadas (índice de textos no caminho, consulta linear de PowerClip, prévia de redimensionamento por transformação direta do caminho, rotação sem reconstruir curvas, cache de pintura e seleção em lote sem atualizar o painel milhares de vezes), preservando exatamente o resultado vetorial do rastreio
- **Converter em bitmap (Bitmaps > Converter em bitmap...):** diálogo com resolução em DPI e modos RGB, CMYK, tons de cinza, **preto e branco (1 bit) com limiar regulável por controle deslizante e pré-visualização em tempo real**, linha artística e tela de meio tom (retícula), com prévia ao vivo também para os ajustes de contorno e retícula
- **Imagens recortadas ou convertidas em bitmap:** redimensionamento pelas laterais e topo/base funciona de forma independente, mantendo os pixels nativos e as alças sob o ponteiro
- **Cantos e escala do contorno (estilo CorelDRAW):** contornos grossos mantêm cantos retos por padrão (sem corte diagonal) e têm a opção Retos ou Arredondados na barra de formatação e no painel de Propriedades; a opção **Escalar com objeto** (desmarcada por padrão, como no CorelDRAW) define se a espessura do contorno acompanha o tamanho do objeto ao ampliar/reduzir ou permanece fixa, e é salva no documento e desfazível; a **caixa de contorno** (ícone de contorno na barra de formatação, botão Opções do contorno... no painel ou atalho F12) reúne cor, espessura, estilo, cantos e Escalar com o objeto, como a Outline Pen do CorelDRAW
- **Perspectiva** (Efeitos > Perspectiva...): 4 alças nos cantos com prévia em tempo real para distorcer formas, curvas, textos e imagens em perspectiva; Enter ou clique fora do quadrilátero aplica com desfazer e Esc cancela
- **Ajustar curva de tom** (Bitmaps > Ajustar curva de tom... ou menu de contexto da imagem): diálogo estilo CorelDRAW com gráfico e histograma, canais RGB/Vermelho/Verde/Azul, pontos de controle arrastáveis, campos de Entrada/Saída, predefinições, Auto ajustar, prévia ao vivo no desenho e aplicação desfazível preservando a transparência
- **Editar bitmap com nós** (Ferramenta Forma/F10): 4 nós nos cantos com borda pontilhada; arraste para recortar, dê duplo clique na borda para adicionar nós, duplo clique no nó (inclusive no recém-criado) para excluí-lo e duplo clique no interior da imagem para encerrar os nós e ativar as alças de rotação (estilo CorelDRAW); use **Nós > Nó em curva / Nó reto** (ou Ctrl+clique no nó) para criar curvas com alças editáveis (prévia em tempo real, sem vetorizar e preservando a resolução nativa); a ferramenta Forma não cria retângulos no vazio; **PowerClip** (Objeto > PowerClip) coloca a imagem dentro de uma forma vetorial
- **Ferramenta Forma (F10):** arraste no vazio ao redor dos nós para selecionar todos os nós dentro de um retângulo de seleção; Shift soma à seleção e Ctrl+A seleciona todos; em retângulos, arraste qualquer nó de canto para arredondar os cantos — os nós correm sobre a linha do contorno acompanhando o raio e o movimento do mouse (a antiga bolinha azul de raio foi removida da seleção)
- **Barra de posição:** campos X/Y/L/A em cm, arredondamento por canto em px, **ângulo de rotação** em graus abaixo do arredondamento (atualiza o objeto em tempo real ao digitar ou girar pelas alças, com um único desfazer; objetos agrupados giram juntos em torno do mesmo ponto de rotação, sem deslocamento, inclusive com sombra projetada, e a sombra acompanha o giro como no CorelDRAW) e **cadeado de proporção** ao lado de L:/A: (fechado mantém largura/altura proporcionais ao digitar ou redimensionar; aberto permite tamanho individual, como no CorelDRAW)
- **Ponto de rotação estilo CorelDRAW:** no modo de rotação (duplo clique no objeto/grupo), o círculo com ponto no centro é o centro relativo; arraste-o para girar em torno de outro ponto, dê duplo clique para voltar ao centro da seleção. O ponto é mantido entre rotações sucessivas, inclusive em grupos com sombra; as alças giram junto com o objeto/grupo (caixa orientada) e textos esticados giram de forma rígida, sem distorcer nem sair do centro
- **Setas direcionais** movem os objetos selecionados (1 px; Shift = 10 px) e as **barras de rolagem** da página têm setas visíveis para rolar
- **Desempenho com várias páginas, imagens e efeitos:** cache de pixmaps e limite de alocação de imagens dimensionados pela RAM da máquina (55% e 70% da RAM física, entre 512 MB e 12 GB e entre 1 GB e 12 GB, respectivamente), miniaturas mipmap das imagens em cache, traçados de glifos com contorno em cache, sombreado/chanfro de extrusão em cache, grade desenhada em lote, seleção/movimentação em lote e troca de páginas sem varredura repetida; rotação e inclinação sem redesenho duplicado para arrastes mais suaves e sem travamentos
- **PowerClip interativo:** selecione o objeto, clique no ícone PowerClip, clique na forma de destino (o conteúdo é centralizado automaticamente na forma, como no CorelDRAW, mesmo que esteja longe) e use a mini barra flutuante acima do objeto para **Editar**, **Excluir** ou **Fechar** (ou o botão direito para Editar/Remover PowerClip, com prévia do recorte em tempo real)
- **Zoom com barra de rolagem** na barra inferior (10%–400%), com setas ◀/▶ para diminuir/aumentar, além de Ctrl+roda do mouse; o documento inicia com zoom padrão de **100% com a página inteira enquadrada perfeitamente na horizontal e na vertical** (100% = página ajustada; redimensionar a janela mantém o enquadramento em 100%, e o mesmo vale para a Visualização de impressão)
- **Caixa de seleção estilo CorelDRAW** ao redor do objeto selecionado, com 8 alças para redimensionar (cantos e laterais) e alça superior para girar — arrastando com o mouse, com desfazer/refazer
- **Texto digitado direto na página** (sem caixa de diálogo): clique com a ferramenta Texto e digite; Enter/Esc ou clique fora termina; duplo clique em um texto existente edita na hora, posicionando o cursor no ponto clicado sem faixa de seleção e aceitando clique em qualquer espaço entre as letras (estilo CorelDRAW), sem destaque de seleção residual ao sair
- Painel de propriedades à direita:
  - Posição X/Y, largura, altura e rotação
  - Cor de preenchimento e de contorno
  - Espessura do contorno e opacidade
  - Sem seleção, essas cores valem para os próximos desenhos
- **Desfazer / Refazer** (Ctrl+Z / Ctrl+Y)
- Duplicar (Ctrl+D), excluir (Delete), selecionar tudo (Ctrl+A)
- **Agrupar (Ctrl+G) / Desagrupar (Ctrl+U):** agrupa e desagrupa objetos e textos selecionados, inclusive com contorno e sombra projetada/extrusão, preservando os efeitos; Ctrl+A, Ctrl+G e Ctrl+U também funcionam com o foco nos campos de contorno/sombra da barra, e arrastar no vazio com a ferramenta Sombra/Gradiente/Transparência ativa desenha o retângulo de seleção para selecionar vários; o retângulo seleciona todos os objetos da área, inclusive camadas sobrepostas/coincidentes (não só a que está na frente)
- **Sombra projetada e extrusão:** a caixinha flutuante acima do objeto mostra apenas ícones (modo atual, cor, ajustes e excluir sombra); os ajustes finos (predefinição, opacidade, desfoque, mesclagem, distância, direção, profundidade, tipo e chanfro) ficam na seção Sombra do painel de Propriedades, que o ícone de ajustes abre à direita (fora da área do desenho), e o ícone de excluir sombra remove o efeito da seleção com desfazer
- Setas do teclado movem a seleção (Shift = 10 px)
- Zoom: Ctrl+roda do mouse, Ctrl+＋/－, ajustar à página (Ctrl+0), 100% (Ctrl+1)
- Salvar/abrir projeto em arquivo próprio `.sdr` (único formato de salvamento; arquivos antigos `.sdraw`/`.silkdraw.json` ainda abrem para leitura)
- Importar imagens raster (PNG/JPG/BMP/GIF/WebP/TIFF) e **SVG como objetos vetoriais editáveis** (curvas, textos, imagens e degradês)
- Exportar a página em **PNG** (3x) e **SVG**

## Como rodar

### Linux

```bash
cd ~/silkdraw
chmod +x run.sh
./run.sh
```

Ou manualmente:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

> **Se aparecer o erro** `Could not load the Qt platform plugin "xcb"`:
> falta a biblioteca `libxcb-cursor0`. O `run.sh` tenta resolver isso sozinho, baixando a biblioteca para dentro da pasta do projeto. Se preferir instalar no sistema: `sudo apt install libxcb-cursor0`.

### Windows

Dê dois cliques em `run.bat`, ou no Prompt de Comando / PowerShell:

```bat
cd C:\caminho\silkdraw
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Gerar o executável (.exe / binário Linux)

Com [PyInstaller](https://pyinstaller.org) instalado no ambiente virtual:

```bash
pip install pyinstaller
pyinstaller --windowed --name SilkDraw main.py
```

- No **Windows** o resultado é `dist\SilkDraw\SilkDraw.exe`
- No **Linux** o resultado é `dist/SilkDraw/SilkDraw`

## Gerar o pacote .deb (Linux)

```bash
./packaging/build-deb.sh
```

Isso gera `dist-deb/silkdraw_9.8_amd64.deb` com o executável, atalho no menu de aplicativos, ícone e a biblioteca `libxcb-cursor` embarcada (para abrir em distros onde ela não vem instalada). A sequência de versões avança 1.0, 1.1, ... 1.9 e, ao chegar em 1.10, passa para 2.0 (e assim por diante).

Para instalar:

```bash
sudo apt install ./dist-deb/silkdraw_9.8_amd64.deb
silkdraw
```

Para remover: `sudo apt remove silkdraw`.

## Teste rápido (sem abrir janela)

```bash
QT_QPA_PLATFORM=offscreen python tests/smoke_test.py
```

## Atalhos principais

| Atalho | Ação |
|---|---|
| V / H / R / E / L / P / B / T | Ferramentas selecionar, mão, retângulo, elipse, linha, caneta Bézier, traço livre, texto |
| Esc / Enter | Terminar caminho Bézier ou edição de nós/texto |
| Ctrl+Z / Ctrl+Y | Desfazer / refazer |
| Ctrl+D | Duplicar seleção |
| Delete | Excluir seleção |
| Ctrl+A | Selecionar tudo |
| Ctrl+G / Ctrl+U | Agrupar / desagrupar seleção |
| Ctrl+Home / Ctrl+End | Enviar para trás / trazer para frente |
| Ctrl+S | Salvar projeto |
| Ctrl+roda do mouse | Zoom |
| Setas | Mover seleção (com Shift, 10 px) |

## Estrutura do projeto

```
silkdraw/
├── main.py               # ponto de entrada
├── run.sh / run.bat      # instala dependencias e abre o programa
├── requirements.txt
├── app/
│   ├── main_window.py    # janela, menus, ferramentas e painel de propriedades
│   ├── view.py           # tela: zoom, rolagem e eventos do mouse
│   ├── scene.py          # pagina, fundo e grade
│   ├── selection.py      # caixa de selecao com alcas (redimensionar/girar)
│   ├── node_overlay.py   # nos e alcas dos caminhos Bezier
│   ├── color_palette.py  # faixa de cores rolavel + barra de cores utilizadas
│   ├── rulers.py         # reguas em cm (padrao CorelDRAW)
│   ├── icons.py          # icones desenhados das ferramentas (estilo CorelDRAW, coloridos)
│   ├── calendar_tool.py  # gerador e opcoes do calendario vetorial
│   ├── table_tool.py     # gerador e opcoes da tabela vetorial
│   └── models.py         # objetos vetoriais, salvamento e desfazer/refazer
└── tests/
    └── smoke_test.py
```

## Próximas etapas (para ficar mais parecido com o CorelDRAW)

1. **Camadas** e painel de objetos
2. Edição de bitmap (pincel/borracha) para arquivos PNG importados
3. Texto sobre trajetória, fontes, gradientes
4. Exportação PDF e suporte a CMYK para gráfica
5. Se o desempenho com desenhos enormes virar problema, portar a mesma arquitetura para **C++ com Qt6** mantendo o mesmo desenho de cena/ferramentas

## Observação honesta

Python + PySide6 é ótimo para prototipar rápido e aprender. Um programa profissional com arquivos muito pesados pode pedir uma segunda versão em C++/Rust no futuro — mas tudo que você aprender aqui (cena, itens, seleção, transformação, exportação) reaproveita diretamente.
