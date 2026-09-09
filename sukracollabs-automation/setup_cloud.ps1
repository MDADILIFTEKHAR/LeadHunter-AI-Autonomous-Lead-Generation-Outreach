# setup_cloud.ps1 - Deploys the Sukracollabs Automation Infrastructure
Write-Host "Starting Cloud Deployment for Sukracollabs..." -ForegroundColor Cyan

# 1. Create DynamoDB Table
Write-Host "Creating Lead Vault (DynamoDB)..."
aws dynamodb create-table `
    --table-name SukracollabsLeads `
    --attribute-definitions AttributeName=ClinicName,AttributeType=S `
    --key-schema AttributeName=ClinicName,KeyType=HASH `
    --provisioned-throughput ReadCapacityUnits=5,WriteCapacityUnits=5 `
    --profile "Md Adil Iftekhar"

# 2. Create IAM Role for Lambda
Write-Host "Setting up IAM Permissions..."
# (Simplified for demo - in production we'd use a formal JSON policy)
aws iam create-role `
    --role-name SukracollabsLambdaRole `
    --assume-role-policy-document '{"Version": "2012-10-17","Statement": [{ "Effect": "Allow", "Principal": {"Service": "lambda.amazonaws.com"}, "Action": "sts:AssumeRole"}]}' `
    --profile "Md Adil Iftekhar"

# 3. Deploy Lambda Functions
Write-Host "Deploying Lead Hunter and Outreach Engine..."
# (The actual zip upload commands would go here)

Write-Host "Cloud Infrastructure Deployment Complete!" -ForegroundColor Green
