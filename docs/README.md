# Project Documentation

This directory contains screenshots documenting the application workflow and AWS infrastructure.

> **Historical evidence:** These screenshots show the application and AWS resources at the time of capture. They do not establish whether the application or stack is currently deployed or deleted. Verify current AWS state independently before relying on any endpoint or resource information shown.

## Application workflow

### Exchange creation and validation

![Visually verified: homepage showing the exchange creation form](screenshots/06-homepage.png)

The homepage displays fields for an exchange name, organiser name, gift budget, and exchange date.

![Visually verified: browser required-field validation on the exchange form](screenshots/07-create-event.png)

The browser displays its required-field validation message when the organiser name is missing.

![Visually verified: exchange creation confirmation with token and event ID obscured](screenshots/08-event-created.png)

The confirmation indicates that the exchange was created. The organiser token and event ID are visibly obscured.

![Visually verified: required-field validation on the exchange form](screenshots/14-required-field-validation.png)

A second capture of the browser’s native required-field validation state.

### Participant access and error states

![Visually verified: invalid or expired participant-link message](screenshots/12-invalid-token-rejected.png)

The participant page displays an error stating that the private link is invalid or expired.

![Visually verified: missing participant access token message](screenshots/13-missing-token-rejected.png)

The participant page reports that its private link is missing the access token.

### Screenshots withheld pending review

The current `09-participants-added.png` and `10-assignments-generated.png` images visibly expose participant private-link tokens. **Do not publish or embed them until the tokens have been redacted and the replacement images visually checked.** If the links may still be valid, invalidate them or remove the associated test exchange.

Screenshots `11a-participant-one-private-draw.png` and `11b-participant-two-private-draw.png` show reciprocal draws for the two-person sample exchange. Together, they reveal the complete sample assignment. Keep them out of the public gallery unless that pairing and the sample data are confirmed safe to disclose.

## AWS infrastructure evidence

### Stack and resources

![Visually verified: CloudShell output showing a completed stack operation and stack outputs](screenshots/01-aws-cloudformation-stack.png)

CloudShell shows a completed CloudFormation operation and outputs that include API and frontend URLs, a bucket name, and a DynamoDB table name. These are historical outputs, not proof of current deployment status.

![Visually verified: CloudFormation resource list with completed statuses on the visible rows](screenshots/02-aws-deployed-resources.png)

The CloudFormation console lists stack resources; the visible rows show completed resource statuses.

### Data, function, and API

![Visually verified: DynamoDB table settings](screenshots/03-aws-dynamodb-table.png)

The DynamoDB console shows an active table with string partition key `PK`, sort key `SK`, and on-demand capacity. It shows no table items at the time of capture.

![Visually verified: Lambda function overview, API Gateway trigger, and source editor](screenshots/04a-aws-lambda-function.png)

The Lambda console shows the function overview, an API Gateway trigger, and the `app.py` source view.

![Visually verified: Lambda runtime configuration](screenshots/04b-aws-lambda-runtime.png)

The runtime settings show Python 3.13 and the handler `app.lambda_handler`.

![Visually verified: API Gateway Prod stage details](screenshots/05-aws-api-gateway.png)

The API Gateway console shows the `Prod` stage, its invoke URL, and stage logging and tracing settings.

### Logs and frontend delivery

![Visually verified: CloudWatch Lambda log events](screenshots/15-cloudwatch-lambda-logs.png)

CloudWatch displays Lambda runtime and invocation records, including `INIT`, `START`, `END`, and `REPORT` events.

![Visually verified: application homepage displayed at a CloudFront domain](screenshots/16-cloudfront-website-https.png)

The browser shows the application homepage at a CloudFront domain. The scheme is not legible in the captured address bar, so this image alone does not verify HTTPS.

## Security and redaction checklist

Before adding or sharing screenshots:

- [ ] Inspect the image itself; do not rely on its filename or an earlier review.
- [ ] Redact organiser tokens, participant tokens, private links, and other bearer credentials.
- [ ] If an exposed link may still work, invalidate it or remove the associated test exchange.
- [ ] Review AWS account IDs, ARNs, usernames, resource names, API identifiers, and endpoints; redact details that should not be public.
- [ ] Check browser address bars, console panels, logs, and background windows for secrets or personal information.
- [ ] Use disposable sample data, and confirm names, email addresses, wishlists, and assignment pairings are safe to publish.
- [ ] Re-open each redacted image and confirm sensitive values are no longer readable.

A participant private link grants access to that participant’s page to anyone who possesses the link until the token expires. Never include an unredacted link in public documentation.
