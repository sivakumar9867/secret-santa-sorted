# Secret Santa, Sorted

**A serverless Secret Santa gift-exchange application built with AWS.**

Secret Santa, Sorted helps an organiser create a gift exchange, add participants, generate random assignments, and share private links so each participant can view only their own draw.

The project was built by **Team ByteForce** for **Winter Hacks 2026**, organised by **WeMakeDevs × AWS Builder Center**.

> **Project status:** The application was deployed and its main workflow was exercised during development. The AWS stack was subsequently deleted, so the repository should be treated as the source code and deployment documentation—not as a currently hosted live application.

## Project Overview

Traditional Secret Santa exchanges can involve manual name drawing and sharing results individually. This project provides a small web application that manages the exchange workflow while keeping each participant's assignment private.

The organiser creates an event with a name, budget, and exchange date, then adds participants. The application generates a random assignment in which nobody is assigned to themselves. Each participant uses an individual private link to view their recipient and manage their wishlist.

## Objectives

- Simplify the creation and management of a Secret Santa exchange.
- Generate random assignments without self-assignment.
- Keep participant draws private through individual access links.
- Avoid requiring participant accounts or passwords.
- Use managed AWS services and a serverless backend.
- Keep the infrastructure reproducible through AWS SAM and CloudFormation.

## Key Features

- **Exchange creation:** Set the event name, organiser name, budget, and exchange date.
- **Participant management:** Add participants to an open exchange.
- **Random assignment:** Generate a shuffled assignment in which no participant receives their own name.
- **Private participant access:** Give each participant a unique link for viewing their own draw.
- **Wishlist support:** Participants can save and update gift preferences.
- **Input validation:** Validate required event fields, budget, date, participant details, and wishlist length.
- **Token expiry:** Participant access records include a 30-day expiry.
- **No participant accounts:** Participants do not need to register or sign in.

## Application Workflow

1. The organiser creates an exchange.
2. The application returns an organiser token. It is shown once and must be saved securely.
3. The organiser adds participants and copies each participant's private link.
4. Participants open their own links and can add gift preferences to their wishlists.
5. The organiser generates the assignments after at least two participants have been added.
6. Each participant opens their private link to view only their assigned recipient.

**Important:** The application does not send email. The organiser shares participant links manually.

## System Architecture

The application uses a serverless AWS architecture.

```mermaid
flowchart TD
    A[User browser] --> B[Amazon CloudFront]
    B --> C[Private Amazon S3 bucket]
    A --> D[Amazon API Gateway]
    D --> E[AWS Lambda - Python 3.13]
    E --> F[Amazon DynamoDB]
    E --> G[Amazon CloudWatch Logs]
```

- The frontend is stored in a private S3 bucket.
- CloudFront serves the frontend over HTTPS and accesses the bucket through Origin Access Control.
- API Gateway exposes the application API.
- Lambda runs the Python backend.
- DynamoDB stores event, participant, assignment, and token-access records.
- CloudWatch stores Lambda logs.

The architecture avoids managing application servers. AWS SAM and the CloudFormation template describe the infrastructure.

## Technology Stack

| Area | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python 3.13, AWS Lambda |
| API | Amazon API Gateway |
| Database | Amazon DynamoDB |
| Static hosting | Amazon S3 |
| Content delivery | Amazon CloudFront |
| Infrastructure | AWS SAM, AWS CloudFormation |
| Monitoring | Amazon CloudWatch |
| Testing | Python `unittest`, mock DynamoDB table |

## AWS Services

| AWS service | Purpose in this project |
|---|---|
| Amazon S3 | Stores the frontend files in a private bucket. |
| Amazon CloudFront | Delivers the frontend over HTTPS using an Origin Access Control connection to S3. |
| Amazon API Gateway | Routes HTTP requests to the Lambda backend. |
| AWS Lambda | Executes event, participant, wishlist, and assignment logic. |
| Amazon DynamoDB | Stores exchange data, participants, assignments, and token records. |
| AWS CloudWatch | Collects Lambda logs for troubleshooting. |
| AWS SAM / CloudFormation | Defines and deploys the application infrastructure. |

## Backend Implementation

The backend is implemented in `backend/functions/app.py`.

The main API operations include:

| Operation | Method and route | Purpose |
|---|---|---|
| Health check | `GET /health` | Returns application health information. |
| Create exchange | `POST /events` | Creates an event and returns the organiser token. |
| Add participant | `POST /events/{event_id}/participants` | Adds a participant and returns a private link. |
| Generate assignments | `POST /events/{event_id}/assign` | Generates a random assignment for each participant. |
| Read participant page | `GET /participant/{token}` | Returns the participant's own exchange details and draw. |
| Update wishlist | `PUT /participant/{token}` | Saves the participant's wishlist. |

The assignment logic shuffles participant identifiers and checks that no giver is assigned to themselves. It retries the shuffle when a self-assignment occurs.

Assignment records are written individually. If a write or the event-status update fails, the handler attempts to remove the assignment records already created. This is a compensating rollback approach; it is not a single atomic DynamoDB transaction.

## Database Design

The DynamoDB table uses a composite primary key:

- `PK` — partition key (String)
- `SK` — sort key (String)

The application uses key patterns to group related records:

| Record | Partition key | Sort key |
|---|---|---|
| Event metadata | `EVENT#{event_id}` | `META` |
| Participant | `EVENT#{event_id}` | `PARTICIPANT#{participant_id}` |
| Assignment | `EVENT#{event_id}` | `ASSIGNMENT#{giver_id}` |
| Participant token access | `TOKEN#{sha256(token)}` | `ACCESS` |

The token-access record stores the event ID, participant ID, and expiry timestamp. DynamoDB TTL is enabled on the `ttl` attribute.

## Security Considerations

- The S3 frontend bucket blocks public access.
- CloudFront uses Origin Access Control to read frontend objects.
- The frontend is delivered over HTTPS through CloudFront.
- The organiser token is generated using Python's `secrets` module and only its SHA-256 hash is stored.
- Participant tokens are generated using `secrets`; only their SHA-256 hashes are used as database keys.
- Participant access records expire after 30 days.
- Token comparisons for organiser access use `secrets.compare_digest`.
- API responses include `Cache-Control: no-store`.
- Private links and tokens must not be published in screenshots, logs, issues, or documentation.

A private participant link is a bearer credential: anyone who obtains it may be able to access that participant's page until the token expires. Share links only with their intended recipients.

## Challenges and Implementation Notes

### DynamoDB assignment write handling

During development, assignment generation returned an HTTP 500 while the backend was using a low-level DynamoDB transaction request. The observed validation error involved a key type mismatch.

The assignment-writing path was changed to use the DynamoDB Table resource's `put_item` method with native Python values. The handler records the keys it has written and attempts to delete those records if a later operation fails. It then updates the event status after the assignment writes.

This resolved the assignment-generation issue observed during the deployed workflow. The resulting implementation uses compensating cleanup rather than an atomic multi-item transaction.

## Testing and Validation

The repository includes `backend/tests/test_workflow.py`. It defines tests for:

- The event creation and participant workflow.
- Organiser-token rejection.
- Assignment generation and the no-self-assignment condition.
- Participant access through private links.
- Wishlist updates.
- Invalid and expired participant tokens.
- Required event-field validation.
- The minimum participant requirement for assignment generation.

Run the tests from the repository root:

```bash
python -m unittest discover -s backend/tests -v
```

The tests use a mock table rather than a live DynamoDB table. A passing mock-based test does not replace validation against deployed AWS services.

## Repository Structure

```text
secret-santa-sorted/
├── backend/
│   ├── functions/
│   │   └── app.py
│   └── tests/
│       └── test_workflow.py
├── docs/
│   ├── README.md
│   └── screenshots/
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

## Deployment

The infrastructure is defined in `infrastructure/template.yaml` and is intended to be deployed with AWS SAM.

### Prerequisites

- An AWS account with permissions to create the resources defined in the template.
- AWS CLI configured for the intended account and region.
- AWS SAM CLI installed.
- Python 3.13-compatible build environment.

### Build and deploy

Run these commands from the repository root:

```bash
sam build --template-file infrastructure/template.yaml
sam deploy --guided --template-file .aws-sam/build/template.yaml
```

After deployment, retrieve the stack outputs:

```bash
aws cloudformation describe-stacks \
  --stack-name secret-santa-sorted \
  --query "Stacks[0].Outputs" \
  --output table
```

Use the newly generated API and frontend URLs from the outputs when configuring the frontend. Upload the frontend files to the newly created bucket and invalidate the CloudFront cache after updating hosted files.

> Deployment creates AWS resources that may incur charges. Review the resources, region, pricing, and expected costs before deploying. The previous development stack has been deleted; historical URLs and resource identifiers should not be reused as active endpoints.

## Screenshots and Evidence

The screenshots below are stored in [`docs/screenshots/`](docs/screenshots/). They are embedded as repository evidence; open each image to inspect its actual contents.

![Screenshot 01](docs/screenshots/01-aws-cloudformation-stack.png)

![Screenshot 02](docs/screenshots/02-aws-deployed-resources.png)

![Screenshot 03](docs/screenshots/03-aws-dynamodb-table.png)

![Screenshot 04a](docs/screenshots/04a-aws-lambda-function.png)

![Screenshot 04b](docs/screenshots/04b-aws-lambda-runtime.png)

![Screenshot 05](docs/screenshots/05-aws-api-gateway.png)

![Screenshot 06](docs/screenshots/06-homepage.png)

![Screenshot 07](docs/screenshots/07-create-event.png)

![Screenshot 08](docs/screenshots/08-event-created.png)

![Screenshot 09](docs/screenshots/09-participants-added.png)

![Screenshot 10](docs/screenshots/10-assignments-generated.png)

![Screenshot 11a](docs/screenshots/11a-participant-one-private-draw.png)

![Screenshot 11b](docs/screenshots/11b-participant-two-private-draw.png)

![Screenshot 12](docs/screenshots/12-invalid-token-rejected.png)

![Screenshot 13](docs/screenshots/13-missing-token-rejected.png)

![Screenshot 14](docs/screenshots/14-required-field-validation.png)

![Screenshot 15](docs/screenshots/15-cloudwatch-lambda-logs.png)

![Screenshot 16](docs/screenshots/16-cloudfront-website-https.png)

## Limitations and Possible Improvements

- Participant links are shared manually; email delivery is not implemented.
- Participants do not have accounts or password-based sign-in.
- A private link is a bearer credential and must be handled carefully.
- The current assignment write-and-cleanup process is not an atomic transaction.
- The current implementation supports up to 40 participants per exchange.
- Organiser recovery and participant-link reissue flows are not implemented.
- Future work could add automated notifications, stronger organiser recovery, and additional integration tests against a temporary AWS environment.

## Hackathon

**Event:** Winter Hacks 2026  
**Organisers:** WeMakeDevs × AWS Builder Center  
**Team:** ByteForce

## Contributions

- [sivakumar9867](https://github.com/sivakumar9867) — Project contribution

---

*This README describes the implementation and evidence present in this repository. Screenshots and historical deployment evidence do not mean the AWS application is currently running.*
