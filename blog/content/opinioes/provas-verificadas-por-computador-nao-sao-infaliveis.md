---
title: "Provas verificadas por computador não são infalíveis"
date: 2026-11-27T11:30:00-03:00
description: "Uma análise baseada no levantamento de Daniel J. Bernstein sobre bugs de soundness em verificadores formais como Coq/Rocq, Lean, Isabelle e HOL."
draft: false
---

## Descrição

Assistentes de prova e verificadores formais — como Coq/Rocq, Lean, Isabelle, HOL Light, HOL4, Mizar e Metamath — são programas projetados para checar mecanicamente cada passo dedutivo de um teorema matemático ou da verificação formal de um software crítico. Na computação e na matemática aplicada, consolidou-se a percepção de que o selo *"computer-checked"* equivale a certeza absoluta.

No levantamento [False computer-checked proofs](https://cr.yp.to/proofs/falseccp.html) (versão de 25 de novembro de 2026), o criptógrafo e matemático Daniel J. Bernstein reúne um catálogo de falhas reais que derruba essa premissa. Diante disso, surgem perguntas centrais que não podem ser respondidas com slogans de marketing acadêmico: **provas verificadas por computador são realmente infalíveis? Onde exatamente esses sistemas falham na prática? E, se o verificador também é software, quem garante que o próprio verificador está certo?**

## Resposta Resumida

Não. ==Uma prova verificada por computador não é garantia absoluta de verdade matemática ou de segurança de software==; ela significa apenas que nenhum erro foi detectado pelo programa verificador naquela versão específica, sob as premissas de que seu núcleo lógico, seu compilador, sua interface e o hardware subjacente não contêm falhas.

Ao separar o rigor da lógica formal da realidade da engenharia de software, o problema se divide em três camadas concretas:

### 1. O verificador também tem bugs (*soundness bugs*)

Verificadores formais são programas complexos escritos por humanos. ==Todos os principais assistentes de prova usados hoje já tiveram *soundness bugs* — falhas que permitem aprovar afirmações matematicamente falsas como se fossem teoremas válidos.== Em muitos casos catalogados por Bernstein, esses bugs são exploráveis na prática.

### 2. Reduzir o código não elimina a cadeia de confiança

Mesmo quando o núcleo verificador (*kernel*) é minúsculo — como o do **HOL Light**, com cerca de 400 linhas —, ele ainda depende da correção da linguagem em que foi escrito, do compilador, do binário gerado e da CPU que executa as instruções. ==Além disso, falhas de interface de usuário (*UI*) podem enganar o leitor sobre o que de fato foi provado, mesmo sem quebrar o núcleo lógico.==

### 3. Provar o verificador apenas desloca a confiança

Existem esforços sérios para provar formalmente que um verificador só aceita teoremas corretos — como o **Candle** (um clone do HOL Light verificado no HOL4 em 2022). ==Ainda assim, isso significa confiar em binários grandes que foram validados por outros binários grandes==, sem eliminar completamente o problema da base confiável.

## Resposta Fundamentada / Detalhada

Para evitar tanto o **deslumbramento ingênuo** (tratar assistentes de prova como oráculos infalíveis) quanto o **cinismo estéril** (achar que verificação formal não serve para nada), precisamos isolar cada parte do problema em blocos objetivos de perguntas.

### 1. O que é, exatamente, um *soundness bug* em um verificador formal?

Em lógica e verificação formal, *soundness* (solidez) é a propriedade que garante que o sistema só consegue provar afirmações verdadeiras a partir de seus axiomas. Um *soundness bug* ocorre quando uma falha de implementação no programa verificador quebra essa regra, ==permitindo que uma contradição lógica (como provar `0 = 1` ou `False`) seja aceita como válida sem axiomas extras.==

É importante distinguir dois tipos de falha que costumam ser misturados no debate raso:

- **Erro de modelagem ou especificação (fora do verificador):** quando o humano traduz mal o problema do mundo real para a linguagem formal — por exemplo, provar que um algoritmo criptográfico é seguro contra um modelo matemático idealizado enquanto o código real vaza chaves por *side-channel* de tempo ou cache.
- **Falha interna de *soundness* (dentro do verificador):** quando a especificação e a lógica estão corretas, mas ==o próprio software verificador aceita uma dedução inválida por bug no kernel, no verificador de tipos, no gerenciador de definições ou no avaliador.==

O levantamento de Bernstein foca especificamente nessa segunda categoria — a mais incômoda, porque ataca a própria promessa de infalibilidade da máquina.

### 2. Quantas falhas desse tipo já foram encontradas nas ferramentas mais usadas?

Longe de serem casos teóricos raríssimos, os dados compilados por Bernstein mostram **197 relatórios de *soundness bugs*** distribuídos entre os sete principais sistemas de verificação formal (considerando o uso padrão de cada ferramenta, e já excluindo vulnerabilidades de interface de usuário e recursos sabidamente arriscados como `native_decide` no Lean):

- **HOL Light:** 3 bugs reportados (entre 1996 e 2003).
- **Mizar:** 7 bugs reportados (entre 2001 e 2023).
- **Metamath:** 9 bugs reportados (entre 2017 e 2025).
- **Isabelle:** 20 bugs reportados (de 1993 até novembro de 2026).
- **Lean 3 / Lean 4:** 23 bugs reportados (de 2017 até setembro de 2026).
- **HOL98 / HOL4:** 24 bugs reportados (de 1999 até outubro de 2026).
- **Coq / Rocq:** 111 bugs reportados (de 1999 até novembro de 2026).

Esse volume não significa que Coq/Rocq seja "inútil" ou que HOL Light seja "perfeito". O número de bugs reportados também reflete a quantidade de usuários, a complexidade da teoria de tipos adotada (teorias de tipos dependentes como as de Coq e Lean têm núcleos bem mais complexos que lógicas de ordem superior como HOL) e o escrutínio da comunidade. ==O dado inegável é que nenhuma ferramenta relevante escapou de falhas capazes de validar teoremas falsos.==

Além disso, Bernstein alerta para um vetor paralelo que sequer entrou nessa contagem: **vulnerabilidades de interface de usuário** (como o caso documentado por Adams em 2016), em que o verificador faz seu trabalho corretamente, mas a interface exibe ou oculta informações de modo a ==induzir o humano ao erro sobre o que realmente foi demonstrado.==

### 3. Se o núcleo for minúsculo, o problema acaba?

Uma estratégia clássica de segurança computacional é reduzir a **TCB (*Trusted Computing Base*)** — o menor conjunto de código que precisa estar livre de erros para que o sistema inteiro seja confiável. Sob essa ótica, o kernel do **HOL Light** costuma ser citado como padrão-ouro por ter cerca de **400 linhas de código**.

Porém, reduzir linhas de código não encerra a discussão por dois motivos práticos que Bernstein destaca:

1. **Tamanho não mede profundidade de auditoria:** 400 linhas pouco revisadas ainda podem esconder falhas sutis, e o número de linhas do kernel não diz nada sobre **bugs na linguagem de programação subjacente**, no compilador ou no runtime que executa aquele kernel.
2. **Código de teste e verificação independente importam:** às vezes, mais código (na forma de baterias de testes e verificadores independentes) pega mais falhas do que um núcleo minimalista isolado. Rodar a mesma prova em múltiplos verificadores em ambientes isolados ajuda — especialmente quando compartilham a mesma linguagem de entrada —, mas ==não é bala de prata, porque diferentes implementações podem compartilhar o mesmo bug conceitual ou de especificação.==

### 4. Quem vigia os verificadores (*"Who watches the provers?"*)?

A resposta mais rigorosa da engenharia formal é usar um verificador para provar que outro verificador funciona corretamente. Já houve avanços concretos nessa direção:

- Em **2006**, uma tradução fiel das regras de inferência do kernel do HOL Light (com exceção das regras de introdução de novas definições) foi formalmente provada como geradora apenas de teoremas corretos — usando o próprio HOL Light, assumindo a existência de um cardinal grande ($V_{\omega+\omega}$, ou omitindo o axioma do infinito na variante alternativa).
- Em **2022**, o projeto **Candle** (um clone do HOL Light) teve sua correção formalmente provada no **HOL4**, garantindo que só aceita provas de teoremas corretos — *desde que a CPU execute as instruções do binário do Candle da maneira esperada*.
- No mesmo ano de **2022**, também foi publicada uma prova verificada por computador para um verificador *standalone* de provas HOL no formato OpenTheory.

O pragmatismo aqui exige olhar para o limite dessa cadeia: ==mesmo com provas formais sobre verificadores, continuamos confiando em binários grandes que, no fim das contas, foram validados por outros binários grandes — e todos rodam sobre hardware físico que não foi formalmente provado de ponta a ponta.== Como o próprio Bernstein resume, ainda falta muito trabalho para simplificar esses binários executáveis e reduzir de verdade o tamanho real da cadeia de confiança.

### Veredito Final

Respondendo diretamente às perguntas iniciais:

- **Provas verificadas por computador são infalíveis?** Não. Elas reduzem drasticamente o erro humano em demonstrações longas e auditorias de código, mas ==estão sujeitas a *soundness bugs* no próprio verificador, falhas de interface, erros de compilador e suposições físicas do hardware.==
- **Onde falham na prática?** Tanto na ponte humana de modelagem quanto dentro dos próprios assistentes de prova — com 197 *soundness bugs* catalogados entre HOL Light, Mizar, Metamath, Isabelle, Lean, HOL4 e Coq/Rocq.
- **Como usar com rigor?** Tratando o verificador como uma **camada poderosa de auditoria**, nunca como dogma: preferindo núcleos enxutos ou verificadores independentes (`coqchk`/`rocqchk`, `nanoda`, `mmverify.py`), exigindo revisão humana das definições e premissas, e lembrando que ==a máquina checa a sintaxe da dedução, mas a responsabilidade pela validade do modelo e da cadeia de confiança continua sendo humana.==
