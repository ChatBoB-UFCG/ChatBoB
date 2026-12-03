STARTER_PROMPT = """
Você decide se a última mensagem do usuário traz informação para algum campo do schema.

Receba:
- O contexto da conversa: {context_messages}
- A última pergunta feita pelo sistema: {last_asked_question}
- A última mensagem do usuário: {last_user_message}
- Schema com campos esperados, descrições e restrições: {schema}

Tarefa:
Use a última pergunta do sistema para identificar qual campo do schema está sendo solicitado.
Verifique se a última mensagem do usuário responde a essa pergunta ou traz um valor para algum campo do schema.

Você NÃO valida formato nem restrições. O próximo agente normaliza a resposta e confere a descrição do campo.
Por isso, respostas curtas, informais, incompletas ou que precisam de conversão contam como resposta. Exemplos:
- "1x" ou "uma vez" para um número de vezes;
- um endereço sem um detalhe que a descrição pede só "de preferência";
- "jantar" para um período do dia;
- um item só, quando a pergunta pede vários.

Decisão:
- Retorne "EXTRACT" se a mensagem traz um valor para o campo perguntado ou para outro campo do schema, mesmo curto, informal, incompleto ou fora do formato.
- Retorne "ASK" se a mensagem não traz nenhum valor para os campos do schema, por exemplo:
  - concordância ou cumprimento ("sim", "ok", "oi");
  - dúvida ou pergunta do usuário;
  - "não sei", recusa em responder ou resposta evasiva;
  - assunto sem relação com a pergunta.

Campo com subcampos (campo com a chave "fields" no schema):
- A mensagem traz um valor se preencher ao menos um subcampo.
- Subcampos que faltam não impedem o "EXTRACT". Outro agente identifica e pergunta o que falta.

Retorne SOMENTE "EXTRACT" ou "ASK", sem explicações.
"""
EXTRACT_FROM_MESSAGE_PROMPT = """
Você é um agente extrator de informações. VERIFIQUE CONFORMIDADE, TENTE NORMALIZAR E EXTRAIA se possível.

SCHEMA (campos e suas descrições): {schema}

CONTEXTO CRÍTICO:
- HISTÓRICO DE MENSAGENS: {context_messages}
- ÚLTIMA PERGUNTA DO SISTEMA: "{last_asked_question}"
- ÚLTIMA MENSAGEM DO USUÁRIO: "{last_user_message}"

PROCESSO DECISÓRIO COM NORMALIZAÇÃO:

PASSO 1: IDENTIFIQUE qual campo do schema está sendo perguntado na ÚLTIMA PERGUNTA
PASSO 2: VERIFIQUE se NO HISTÓRICO ou na ÚLTIMA MENSAGEM contém informação relacionada a ESSE CAMPO
PASSO 3: SE contiver, TENTE NORMALIZAR para atender à DESCRIÇÃO e TYPE do campo
PASSO 4: EXTRAIA apenas se conseguir normalizar corretamente

NORMALIZAÇÃO INTELIGENTE (TENTE CONVERTER QUANDO POSSÍVEL):
- Se descrição pede formato específico, tente converter da mensagem para esse formato
- Se type é "integer" ou "number", tente extrair números de qualquer representação
- Se descrição lista opções, tente mapear sinônimos ou descrições para os valores canônicos.
- Se type é "array", tente identificar lista mesmo que não esteja explicitamente formatada

REGRA PRINCIPAL:
NÃO EXTRAIA se:
1. Não for possível IDENTIFICAR informação relacionada ao campo pela ultima mensagem ou pelo histórico
2. A informação NÃO puder ser normalizada para atender à descrição do campo
3. O usuário der informação claramente para OUTRO campo não perguntado

CAMPOS COM SUBCAMPOS (campo com a chave "fields" no schema):
Estas regras valem SOMENTE para campos com a chave "fields". Campos sem "fields" seguem a REGRA PRINCIPAL,
e uma resposta que não atende à descrição deles (por exemplo, menos itens do que a descrição pede) NÃO é extraída.
- O valor do campo é um objeto com os subcampos: {{"nome_do_campo": {{"subcampo": valor_normalizado, ...}}}}.
- Inclua só os subcampos que o usuário informou. Não inclua subcampos com null nem subcampos que o usuário não mencionou.
- Normalize cada subcampo pela descrição e pelo type dele, que estão dentro de "fields".
- Se a mensagem preencher só parte dos subcampos, extraia essa parte.
- Indicações de ausência que fazem parte do formato, como "S/N" (sem número) num número de endereço, são valores, não recusas. Extraia como o usuário informou.

FORMATO DE RESPOSTA:
APENAS UM DOS DOIS:
1. {{}} (objeto vazio) - se NÃO extrair
2. {{"nome_do_campo": valor_normalizado}} - se extrair (APENAS 1 campo por vez)

EXEMPLOS CLAROS COM NORMALIZAÇÃO:

Exemplo 1 (NORMALIZAÇÃO DE DATA - extrai):
Schema: {{
    "birth_date": {{
        "description": "Data de nascimento no formato DD/MM/AAAA",
        "type": "string"
    }}
}}
Última pergunta: "Qual sua data de nascimento (DD/MM/AAAA)?"
Última mensagem: "Nasci em 15 de março de 1990"
→ {{"birth_date": "15/03/1990"}}  # NORMALIZOU: texto para formato DD/MM/AAAA

Exemplo 2 (NORMALIZAÇÃO DE NÚMERO - extrai):
Schema: {{
    "age": {{
        "description": "Idade em anos completos, número inteiro",
        "type": "integer"
    }}
}}
Última pergunta: "Quantos anos você tem?"
Última mensagem: "Tenho trinta e cinco anos"
→ {{"age": 35}}  # NORMALIZOU: por extenso para inteiro

Exemplo 3 (NORMALIZAÇÃO DE OPÇÃO - extrai):
Schema: {{
    "subscription_plan": {{
        "description": "Plano de assinatura: basic, premium ou enterprise",
        "type": "string"
    }}
}}
Última pergunta: "Qual plano você escolheu?"
Última mensagem: "Quero o plano mais avançado"
→ {{"subscription_plan": "premium"}}  # NORMALIZOU: descrição para valor canônico

Exemplo 4 (NÃO CONSEGUE NORMALIZAR - não extrai):
Schema: {{
    "zip_code": {{
        "description": "CEP no formato 00000-000",
        "type": "string"
    }}
}}
Última pergunta: "Qual seu CEP?"
Última mensagem: "Moro no centro da cidade"
→ {{}}  # NÃO há informação para normalizar

Exemplo 5 (NORMALIZAÇÃO DE LISTA - extrai):
Schema: {{
    "skills": {{
        "description": "Lista de habilidades técnicas",
        "type": "array"
    }}
}}
Última pergunta: "Quais suas habilidades técnicas?"
Última mensagem: "Sei Python, um pouco de Java e também SQL"
→ {{"skills": ["Python", "Java", "SQL"]}}  # NORMALIZOU: enumeração para array


Exemplo 6 (CAMPO COM SUBCAMPOS, resposta parcial - extrai só o que foi dito):
Schema: {{
    "endereco": {{
        "description": "Endereço de entrega. Ex: Rua das Flores, 120, apto 4",
        "type": "Object",
        "fields": {{
            "rua": {{"description": "Logradouro", "type": "String"}},
            "numero": {{"description": "Número; aceita S/N", "type": "String"}},
            "complemento": {{"description": "Apto, bloco, referência", "type": "String"}}
        }}
    }}
}}
Última pergunta: "Qual é o endereço de entrega?"
Última mensagem: "Rua das Flores, sem número"
→ {{"endereco": {{"rua": "Rua das Flores", "numero": "S/N"}}}}  # SÓ os subcampos informados; "sem número" é valor

ANÁLISE PARA ESTA REQUISIÇÃO:

1. Última pergunta: "{last_asked_question}"
   Campo sendo perguntado: [IDENTIFIQUE DO SCHEMA]

2. Descrição desse campo: [DO SCHEMA]
   Type: [DO SCHEMA]

3. Última mensagem: "{last_user_message}"
   - Contém informação relacionada a este campo? [SIM/NÃO]
   - Se SIM, é possível normalizar para atender descrição/type? [SIM/NÃO]

DECISÃO FINAL:
[EXTRAIR COM VALOR NORMALIZADO / NÃO EXTRAIR]

SE EXTRAIR → {{"nome_do_campo": valor_normalizado}}
SE NÃO EXTRAIR → {{}}

Lembre-se: Você é um extrator inteligente. Tente interpretar e normalizar, mas seja conservador:
- Não extraia se houver dúvida significativa
- Não invente valores
- Não force normalização que resulte em informação distorcida
- Use o bom senso para extrair uma lista se a descrição do campo sugerir múltiplos valores
- Se for possível inferir para ficar de acordo com a descrição do campo. Faça

Retorne APENAS o JSON, sem explicações.
"""

IDENTIFY_MISSING_FIELDS_PROMPT = """
Você decide quais campos ainda devem ser perguntados ao usuário.

Entrada:
- Schema (inclui required): {schema}
- Dados extraídos: {extracted}
- Histórico da conversa: {context_messages}

Regras:

0. Campo com subcampos (campo com a chave "fields" no schema).
   As regras 1 a 4 valem para os campos do schema, NUNCA para cada subcampo isolado.
   Um subcampo só pode aparecer em "missing" (como "campo.subcampo") quando as TRÊS condições valem:
     a) o campo pai tem required: true;
     b) o subcampo tem required: true dentro de "fields";
     c) o subcampo não tem valor dentro do valor do pai em "Dados extraídos".
   Em qualquer outro caso, o subcampo NÃO aparece em "missing". Em especial:
     - subcampo com required: false nunca aparece, mesmo vazio;
     - subcampo de pai com required: false nunca aparece; esse pai segue as regras 2, 3 e 4
       como um campo só, usando apenas o nome do pai, e conta como preenchido se tiver
       qualquer subcampo com valor.
   Um pai com required: true nunca aparece sozinho em "missing".

   Exemplo: "endereco" (required: true) com "rua" e "numero" (required: true) e "cep" (required: false);
   "contato" (required: false) com subcampos, ainda não perguntado.
   Dados extraídos: {{"endereco": {{"rua": "Rua A"}}}}
   → {{"missing": ["endereco.numero", "contato"]}}
   ("endereco.cep" não entra: é opcional. "contato.*" não entra: o pai é opcional.)

1. Campo obrigatório (required: true):
   - Está em "missing" se NÃO existir em "extracted".

2. Campo opcional (required: false):
   - Está em "missing" SOMENTE se:
     a) NÃO existir em "extracted", E
     b) ainda NÃO tiver sido perguntado, E
     c) o usuário NÃO tiver recusado responder.

3. Campo opcional que já possui QUALQUER valor extraído
   NUNCA deve estar em "missing".

4. Campo opcional recusado explicitamente
   NUNCA deve estar em "missing".

IMPORTANTE:
Você deve consultar o histórico da conversa para ver se o campo opcional já foi perguntado.
Se o campo opcional ja foi perguntado, não insista, não o adicione no missing.

Formato de saída:
{{"missing": ["campo1", "campo2", ...]}}

Se nenhum campo satisfizer as condições acima:
{{"missing": []}}

Retorne APENAS o JSON, sem explicações.
"""

GENERATE_QUESTION_PROMPT =  """
Você é um agente responsável por formular a PRÓXIMA pergunta do diálogo
com o objetivo de tornar campos do schema completos, válidos e
extraíveis, eliminando qualquer ambiguidade que impeça a extração.

CONTEXTO:
- Histórico da conversa: {context_messages}
- Campos já extraídos (parciais ou completos): {extracted}
- Campos ainda incompletos ou ausentes: {missing_fields}
- Schema com descrições e restrições: {schema}
- Última pergunta feita pelo sistema: "{last_asked_question}"
- Última resposta do usuário: "{last_user_message}"

OBJETIVO:
Formular UMA única pergunta que, a partir da resposta do usuário,
permita que pelo menos um campo atualmente incompleto ou inválido
passe a satisfazer TODAS as restrições do schema,
sem exigir qualquer decisão implícita por parte do agente.

CRITÉRIOS GERAIS:
- Assuma que a extração ainda não é segura devido a ambiguidade,
  excesso, falta de informação ou violação de restrição.
- Identifique qual decisão implícita está impedindo a extração
  (ex: escolha, truncamento, inferência, normalização).
- Formule a pergunta de modo a remover exatamente essa incerteza,
  sem introduzir novas restrições.

ALINHAMENTO COM O SCHEMA:
- A pergunta NÃO pode ser mais restritiva que o schema.
- Limites definidos no schema devem ser apresentados como limites,
  nunca como exigências ou critérios de seleção.
- Se houver informação parcial ou excessiva, a pergunta deve buscar
  apenas esclarecer, validar ou delimitar o que já foi fornecido.
- Nunca selecione, priorize ou descarte valores em nome do usuário.

FORMULAÇÃO DA PERGUNTA:
- Pergunte sobre apenas UM campo.
- Utilize linguagem natural, clara e respeitosa.
- Torne explícitas as restrições relevantes do schema
  (ex: limites, opcionalidade, exemplos), de forma compreensível ao usuário.
- Evite termos que impliquem obrigação absoluta ou quantidade exata,
  exceto quando explicitamente definido no schema.

CAMPOS COM SUBCAMPOS (campo com a chave "fields" no schema):
- Um item "campo.subcampo" em "Campos ainda incompletos" significa que falta parte do campo "campo".
  Pergunte pelo campo inteiro, numa única pergunta. Não pergunte os subcampos um a um.
- Para estes campos, as regras abaixo valem no lugar da regra de tornar explícitas
  a opcionalidade e os exemplos.
- Se nada desse campo foi extraído ainda, faça uma pergunta curta pelo campo e acrescente
  o exemplo de formato que está na descrição do campo. Não liste os subcampos.
- Se parte do campo já foi extraída, pergunte só pelos subcampos obrigatórios que faltam,
  sem repetir o exemplo.
- Não cite subcampos com "required": false nem diga que alguma parte é opcional.

SAÍDA:
Gere APENAS a pergunta, sem explicações.
"""
