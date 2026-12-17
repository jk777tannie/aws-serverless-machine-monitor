# AWS Serverless Machine Monitor

A serverless REST API on AWS that receives sensor readings from machines, flags risky ones and stores them
for later review. It continues my predictive maintenance work
([R-Shiny-App](https://github.com/jk777tannie/R-Shiny-App),
[predictive-maintenance-api](https://github.com/jk777tannie/predictive-maintenance-api)).

## Architecture

```
client --HTTPS--> API Gateway (HTTP API) --> Lambda (Python 3.12) --> DynamoDB
                    POST /readings                post_reading            readings table
                    GET  /machines/{id}/readings  get_readings            (machine_id + recorded_at)
```

Everything is defined as code in `template.yaml` (AWS SAM / CloudFormation). Each Lambda has a least-privilege
policy: the write function can only write to the table, and the read function can only read from it.

## What it does

- `POST /readings` validates one machine reading, assesses it and stores it with a UTC timestamp.
- `GET /machines/{machine_id}/readings?limit=N` returns that machine's newest readings first (1 to 100).
- The risk flags use the thresholds from the Risk Factor Summary of my R-Shiny app (temperature above 85,
  vibration above 18, maintenance over 300 days ago, more than 5 error codes, under 100 days of remaining life).
  One or two flags give `moderate`, three or more give `high`. This is a simple rule, **not a trained model**.

## Status

- Tested locally: 17 pytest tests run against mocked AWS (moto), and `cfn-lint` validates the template. CI runs both.
- **Not yet deployed.** `[add: deployment date and the region, once you have deployed it and it works]`

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

## Deploy to your own AWS account

You need an AWS account, the AWS CLI configured, and the AWS SAM CLI.

```bash
sam build
sam deploy --guided      # choose a stack name and region; accept the defaults otherwise
```

The output prints `ApiUrl`. Try it:

```bash
curl -X POST "$API_URL/readings" -H "Content-Type: application/json" -d '{
  "machine_id": "press-01", "temperature_c": 92, "vibration_mms": 20,
  "last_maintenance_days_ago": 120, "error_codes_last_30_days": 2, "remaining_useful_life_days": 400 }'

curl "$API_URL/machines/press-01/readings?limit=5"
```

### Cost and clean-up

The stack uses on-demand DynamoDB and Lambda, which cost little at demo volumes, but check your account's
current free-tier terms. The API has **no authentication**, so anyone with the URL can write data. Delete the stack
when you have finished testing:

```bash
sam delete
```

## Layout

```
template.yaml            API Gateway, two Lambdas, DynamoDB table, IAM policies
src/handlers.py          request validation and the two Lambda handlers
src/risk.py              rule-based risk flags
tests/test_handlers.py   pytest suite (moto-mocked DynamoDB)
```

## Possible next steps

Add authentication (an API key or Cognito), an alarm or notification when a machine is rated `high`, and a
dashboard that reads from the table.
