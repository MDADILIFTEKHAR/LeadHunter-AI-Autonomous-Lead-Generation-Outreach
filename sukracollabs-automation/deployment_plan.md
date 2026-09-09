# Sukracollabs Automation Deployment Plan

## 🚀 Goal
Fully automate the discovery and outreach of dentists in Dehradun who lack a professional website.

## 🛠️ Infrastructure (AWS)
1. **DynamoDB Table (`SukracollabsLeads`)**:
   - Partition Key: `ClinicName` (String)
   - Attributes: `Email`, `DoctorName`, `Rating`, `Status`, `LastContacted`.

2. **Lambda Function 1 (`LeadHunter`)**:
   - **Trigger**: EventBridge (Scheduled).
   - **Logic**: Runs `lead_hunter.py` $\rightarrow$ Filters leads $\rightarrow$ Saves to DynamoDB.

3. **Lambda Function 2 (`OutreachEngine`)**:
   - **Trigger**: DynamoDB Stream or EventBridge.
   - **Logic**: Runs `outreach_engine.py` $\rightarrow$ Reads "Pending" leads $\rightarrow$ Sends Gmail $\rightarrow$ Updates status to "Sent".

4. **IAM Role**:
   - Permissions for Lambda to write to DynamoDB and access the internet.

## 📈 Success Metrics
- 100% automated lead discovery.
- 0% duplicate emails sent.
- High-converting professional templates applied to every mail.
