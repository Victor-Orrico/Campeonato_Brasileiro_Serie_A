# Dados do Brasileirão em Números

Esta pasta guarda os dados usados pelo site.

## Fontes

- **Temporadas de 2006 a 2024:** conjunto de dados *Campeonato Brasileiro de Futebol*, de Adão Duque,
  publicado no [Kaggle](https://www.kaggle.com/datasets/adaoduque/campeonato-brasileiro-de-futebol) e no
  [GitHub](https://github.com/adaoduque/Brasileirao_Dataset). Licença: **GNU General Public License, versão 2 (GPL-2.0)**.
  O texto da licença está no arquivo `LICENSE` na raiz do repositório.
- **Temporadas de 2025 em diante:** API do [Football-Data.org](https://www.football-data.org).
  Football data provided by the Football-Data.org API. Esses dados seguem os termos de uso do serviço,
  e não a licença do item anterior.

## Alterações feitas nos dados originais

Estas são as modificações feitas no conjunto de dados original (aviso exigido pela GPL-2.0). Elas começaram em novembro de 2026.

- Foi acrescentada a coluna `ano_campeonato`.
- Alguns nomes de times foram padronizados para ficar iguais em todos os anos (por exemplo, "Vasco da Gama" virou "Vasco"). A lista fica em `NOMES`, no arquivo `scripts/atualizar_jogos.py`.
- As temporadas de 2025 em diante são substituídas automaticamente, a cada 10 minutos, pelos dados do Football-Data.org, pelo script `scripts/atualizar_jogos.py`. Datas e horários estão no horário de Brasília.
- O script recusa a atualização de uma temporada quando os dados recebidos parecem inconsistentes (ver o início do script).

## Arquivos

| Arquivo | Conteúdo |
|---|---|
| `jogos.csv` | Jogos e placares de todas as temporadas |
| `atualizacao.json` | Data e hora (UTC) da última vez em que os resultados mudaram |
| `escudos.json` e `escudos/` | Escudos usados no site. Os escudos são marcas dos respectivos clubes |

## Observação sobre licenças

O arquivo `jogos.csv` reúne dados de duas fontes com condições diferentes (GPL-2.0 e termos do Football-Data.org).
Se você pretende reutilizar esses dados, verifique cada condição separadamente.
