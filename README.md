# Secret Santa, Sorted

Secret Santa, Sorted is a browser-based gift-exchange application with an AWS serverless backend. Organisers create an exchange, add participants, and generate assignments. Participants use private links to view their own draw and manage gift preferences.

> **Deployment status:** Screenshots in this repository document application behavior and AWS resources at the time of capture. They do not establish whether the application is currently deployed. Verify the current AWS state before using any historical endpoint or resource information.

## Features

- Create an exchange with a name, organiser name, budget, and date.
- Add participants with optional email addresses.
- Generate a one-to-one assignment with no self-assignment.
- Give each participant a private link to their draw.
- Let participants view their recipient’s wishlist and save their own.
- Validate required fields and reject invalid or expired access tokens.

An exchange requires at least two participants and supports up to 40. The budget must be positive and no greater than 1,000,000; the application does not specify a currency. Participant links expire after 30 days. Email addresses are optional participant details; the application does not send email.

## Workflows

### Organiser

1. Create an exchange. The organiser token is returned once; save it securely.
2. Add participants and copy each private link when it is returned.
3. Generate assignments after adding at least two participants. Participants can no longer be added after assignment.

The organiser shares participant links manually. There is no organiser sign-in or recovery flow.

### Participant

1. Open the private link provided by the organiser.
2. View exchange details and, once assignments are generated, the recipient’s name and wishlist.
3. Optionally save gift preferences to the participant’s own wishlist.

A private link is a bearer credential: anyone who has it may access that participant’s page until the link expires.

## Architecture

```mermaid
flowchart TD
    Browser[User browser] --> CloudFront[Amazon CloudFront]
    CloudFront --> S3[Private Amazon S3 bucket]
    Browser --> API[Amazon API Gateway]
    API --> Lambda[AWS Lambda - Python 3.13]
    Lambda --> DynamoDB[Amazon DynamoDB]
    Lambda --> Logs[Amazon CloudWatch Logs]
```

The static frontend is stored in a private S3 bucket. CloudFront reads it through Origin Access Control and redirects viewers to HTTPS. The browser calls API Gateway directly; API Gateway invokes the Lambda function, which stores exchange, participant, assignment, and token-access records in DynamoDB. CloudWatch receives Lambda logs. The resources are defined in `infrastructure/template.yaml`.

The DynamoDB table uses string partition and sort keys, `PK` and `SK`. Event metadata, participant records, and assignment records share an event partition; participant-token access records use a partition based on the SHA-256 hash of the token. DynamoDB TTL is enabled for expiring token records.

## API overview

| Method and route | Purpose |
|---|---|
| `GET /health` | Return the health status. |
| `POST /events` | Create an exchange and return its organiser token. |
| `POST /events/{event_id}/participants` | Add a participant and return a private link. |
| `POST /events/{event_id}/assign` | Generate assignments for an exchange. |
| `GET /participant/{token}` | Return the participant’s exchange details and, when ready, their draw. |
| `PUT /participant/{token}` | Save the participant’s wishlist. |

## Technology stack

| Area | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python 3.13, AWS Lambda |
| API | Amazon API Gateway |
| Storage | Amazon DynamoDB |
| Static hosting and delivery | Amazon S3, Amazon CloudFront |
| Infrastructure | AWS SAM, AWS CloudFormation |
| Logs | Amazon CloudWatch |
| Tests | Python `unittest` with a fake table |

## Local testing

The test module contains three test methods. Its fake table is not currently compatible with the assignment-writing code: `FakeTable.put_item` accepts only `Item`, while the application passes a `ConditionExpression` as well. `FakeTable` also has no `delete_item` method for the application’s assignment-cleanup path. As a result, the complete workflow test is expected to fail at assignment generation; the suite has not been executed to confirm its current outcome.

To invoke the tests from the repository root:

```bash
python -m unittest discover -s backend/tests -v
```

The tests use a fake table, not live DynamoDB or other AWS services. The backend imports `boto3`, so it must be available in the local Python environment. This repository does not include a dependency manifest.

## Deploying to AWS

Deployment creates AWS resources that may incur charges. Review the template, account, region, permissions, and expected costs before deploying.

### Prerequisites

- An AWS account and credentials with permission to create the resources in the template.
- AWS CLI configured for the intended account and region.
- AWS SAM CLI.
- A Python 3.13-compatible build environment.

### Build and deploy the infrastructure

Run from the repository root:

```bash
sam build --template-file infrastructure/template.yaml
sam deploy --guided --template-file .aws-sam/build/template.yaml
```

During guided deployment, choose a stack name and retain it for the commands below. The template outputs `ApiUrl`, `FrontendUrl`, `FrontendBucketName`, and `DynamoDBTableName`.

### Configure and upload the frontend

`frontend/js/config.js` defines the API URL with `window.API_BASE_URL`. Before uploading the frontend, set it to the `ApiUrl` output from the stack. The source uses this assignment syntax:

```js
window.API_BASE_URL = "https://<api-id>.execute-api.<region>.amazonaws.com/Prod";
```

Use the actual `ApiUrl` output value; do not deploy the placeholder shown above. Then upload the frontend files to the bucket named by `FrontendBucketName`:

```bash
aws s3 sync frontend/ s3://YOUR_FRONTEND_BUCKET_NAME/
```

Replace `YOUR_FRONTEND_BUCKET_NAME` with the stack output. The template does not upload the frontend files automatically.

To invalidate the CloudFront cache after an upload, retrieve the distribution ID from the stack:

```bash
aws cloudformation describe-stack-resource \
  --stack-name YOUR_STACK_NAME \
  --logical-resource-id FrontendDistribution \
  --query "StackResourceDetail.PhysicalResourceId" \
  --output text
```

Then use the returned ID:

```bash
aws cloudfront create-invalidation \
  --distribution-id YOUR_DISTRIBUTION_ID \
  --paths "/*"
```

Replace the stack name and distribution ID placeholders with the values for your deployment.

## Security considerations

- Organiser and participant tokens are generated with Python’s `secrets` module. The backend stores their SHA-256 hashes rather than the raw tokens.
- Organiser-token checks use `secrets.compare_digest`.
- Participant links are bearer credentials. Share each link only with its intended participant.
- Participant access expires after 30 days. The backend checks the expiry timestamp; DynamoDB TTL handles eventual record cleanup.
- API responses set `Cache-Control: no-store`.
- The S3 bucket blocks public access; CloudFront uses Origin Access Control to retrieve frontend objects.
- Do not publish organiser tokens, participant links, or other credentials in screenshots, logs, issues, or documentation. Review the screenshots in `docs/screenshots/` before sharing them.

## Limitations and not implemented

- Email delivery, invitations, and notifications are not implemented. Organisers share links manually.
- Participants do not have accounts or password-based sign-in.
- Organiser recovery, exchange resumption after a page refresh, and participant-link reissue are not implemented. Organiser state is held in the browser, and the organiser token is not recoverable from the backend.
- Assignments are written as individual DynamoDB items. If a later write or status update fails, the handler attempts to delete assignment records already written. This compensating cleanup is not an atomic DynamoDB transaction.
- Assignment generation retries shuffled orders up to 1,000 times to find one with no self-assignment.
- Automated tests use a fake table and do not validate behavior against deployed AWS services.

## Repository structure

```text
secret-santa-sorted/
├── .gitignore
├── README.md
├── backend/
│   ├── functions/
│   │   └── app.py
│   └── tests/
│       └── test_workflow.py
├── docs/
│   ├── README.md
│   └── screenshots/
│       ├── .gitkeep
│       ├── 01-aws-cloudformation-stack.png
│       ├── 02-aws-deployed-resources.png
│       ├── 03-aws-dynamodb-table.png
│       ├── 04a-aws-lambda-function.png
│       ├── 04b-aws-lambda-runtime.png
│       ├── 05-aws-api-gateway.png
│       ├── 06-homepage.png
│       ├── 07-create-event.png
│       ├── 08-event-created.png
│       ├── 09-participants-added.png
│       ├── 10-assignments-generated.png
│       ├── 11a-participant-one-private-draw.png
│       ├── 11b-participant-two-private-draw.png
│       ├── 12-invalid-token-rejected.png
│       ├── 13-missing-token-rejected.png
│       ├── 14-required-field-validation.png
│       ├── 15-cloudwatch-lambda-logs.png
│       └── 16-cloudfront-website-https.png
├── frontend/
│   ├── css/
│   │   └── style.css
│   ├── js/
│   │   ├── app.js
│   │   ├── config.js
│   │   └── participant.js
│   ├── index.html
│   └── participant.html
└── infrastructure/
    └── template.yaml
```

## Documentation and evidence

See [`docs/README.md`](docs/README.md) for the screenshot gallery, captions, and evidence-review guidance. Screenshots are historical snapshots and do not prove that the AWS application is currently deployed or deleted.

## Credits

Built by Team ByteForce for Winter Hacks 2026, organised by WeMakeDevs and AWS Builder Center.

## Contributions

- [sivakumar9867](https://github.com/sivakumar9867) — Contributor
