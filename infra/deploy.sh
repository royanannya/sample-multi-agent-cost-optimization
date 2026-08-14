#!/usr/bin/env bash
# Deploys the Lambda + DynamoDB stack via AWS SAM.
#
# This creates REAL, billable AWS resources (Lambda function, DynamoDB
# tables, IAM role). Nothing here runs automatically -- you run it
# yourself, on purpose, when you're ready to move off in-process/local
# mode in the Streamlit app.
#
# Prerequisites:
#   - AWS SAM CLI installed (brew install aws-sam-cli)
#   - AWS credentials configured with permission to create the resources
#     above
#
# Usage:
#   bash infra/deploy.sh [stack-name]

set -euo pipefail

STACK_NAME="${1:-horcrux-hunt}"
REGION="${AWS_REGION:-us-west-2}"

cd "$(dirname "$0")"

echo "Building..."
sam build --template-file template.yaml

echo "Deploying stack '$STACK_NAME' to region '$REGION'..."
sam deploy \
  --template-file .aws-sam/build/template.yaml \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --capabilities CAPABILITY_IAM \
  --resolve-s3

echo "Done. Function ARN:"
aws cloudformation describe-stacks \
  --stack-name "$STACK_NAME" \
  --region "$REGION" \
  --query "Stacks[0].Outputs[?OutputKey=='FunctionArn'].OutputValue" \
  --output text
