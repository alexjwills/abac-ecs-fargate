# ABAC Workload Identity Demo - Docker, ECR, ECS Fargate & IAM

A hands-on demo of attribute-based access control (ABAC) enforced on a real, deployed non-human identity (NHI): an ECS Fargate container that can only read engineering-tagged data. I proved this by attempting, and correctly failing, to read finance-tagged data, live, on real AWS infrastructure.

This project extends my existing Terraform IAM portfolio into containerisation. I deliberately linked every stage back into that existing identity and access management work rather than treating Docker as its own separate exercise.

## Why I built this

Most IAM demos stop at policy JSON in a console screenshot. I wanted to go further and prove the policy actually works, from real running code, against real AWS infrastructure. I've also documented the debugging it took to get there, because I think that's more useful to show than a clean first try.

The question I was trying to answer: can a piece of software, not a person, hold a scoped identity that a security boundary genuinely enforces, even if the code itself misbehaves?

The answer, shown in Stage 4 below, is yes.

## Architecture

```
Terraform (project-2.5)

  ECR Repository            IAM Roles
  abac-boto3-demo    +      - Execution role
                             - Task role (department=engineering)
        |                         |
        v                         v
  ECS Fargate Task Definition (ARM64, awsvpc networking)
        |
        v
  Running Fargate Task
  identity = ecs-task-role, department=engineering
  app.py -> boto3.client("s3")
        |
        v
  S3 bucket: <bucket-name>
    engineering/  -> granted
    finance/      -> denied
    marketing/    -> untested
```

The task role carries the `department=engineering` tag directly. A shared IAM policy grants `s3:GetObject` only where the requested object's tag matches the caller's `PrincipalTag`. This is attribute-based access control, not a hardcoded allow list.

## What this actually shows

- Containerisation fundamentals (images, layers, lifecycle) - Stage 0
- ABAC policy design and live verification via boto3/STS - Stage 1
- Credential hygiene: nothing baked into images, everything mounted or auto-injected - throughout
- Config parameterisation via `.env` and environment variables, no hardcoded secrets - Stages 1-4
- Private container registry usage with Amazon ECR - Stage 2
- Infrastructure as code for the registry, including a real drift/import scenario - Stage 3
- Non-human identity (NHI) via ECS task roles - Stage 4, the centrepiece
- Execution role vs task role separation, least privilege for two distinct jobs - Stage 4
- ARM64/Graviton architecture selection for cost efficiency - Stage 4
- CloudWatch Logs for remote debugging - Stage 4

## The centrepiece result

A live ECS Fargate task, with no explicit credential handling code at all, running as `arn:aws:sts::<account>:assumed-role/ecs-task-role/<task-id>`:

```
engineering/
finance/
finance/Screenshot....png
marketing/
Access denied: ...s3:GetObject... on "finance/Screenshot....png" because no identity-based
                policy allows the s3:GetObject action
Access granted
Access denied: ...s3:GetObject... on "finance/Screenshot....png" because no identity-based
                policy allows the s3:GetObject action
```

The container never calls `sts.assume_role()`. It never sees a credentials file. It just is the tagged identity for its entire lifetime, because ECS injects temporary credentials the moment it starts. The security boundary holds no matter what the application code does, because it's enforced at the infrastructure layer, not the application layer.

## Real debugging I hit along the way

Clean first try demos are common and forgettable. These weren't first try, and that's the point:

- **ListBucket denied entirely.** The ABAC policy scoped `Resource` to the object level ARN (`bucket/*`) for both `GetObject` and `ListBucket`, but `ListBucket` is a bucket level action and needs the bucket's own ARN, no `/*`. Fixed by splitting into two policy statements.
- **A "tagged" object that wasn't actually tagged.** The `engineering/` object was denied even under the engineering identity, because its name suggested a department but it had never actually been given a `department` tag. Naming and tagging are unrelated in S3.
- **Infrastructure drift, resolved properly.** A hand built ECR repository collided with Terraform trying to create the same name. I resolved this with `terraform import` rather than deleting and recreating anything, which is a real, common IaC scenario.
- **CannotPullContainerError: linux/amd64 mismatch.** The image was built natively as arm64 on my Apple Silicon Mac, but Fargate defaulted to x86_64. Fixed by explicitly configuring the task definition's `runtime_platform` for ARM64/Graviton, which was a deliberate cost efficiency choice rather than a workaround.
- **Container crash after the architecture fix.** Old `sts.assume_role()` / `profile_name="portfolio"` code was still in the already pushed image, since editing the local file does nothing to an image that's already sitting in ECR. Had to rebuild and re-push, which was a good reminder to redeploy after every code change.
- **Missing environment variable on Fargate.** My local `.env` via volume mount pattern has no equivalent on Fargate since there's no host filesystem to mount from. Fixed via the task definition's own `environment` block instead.

## Decisions I made intentionally

Not every possible extension made it in. Each of these was a considered trade-off, not something I forgot:

- **ECS Fargate over Kubernetes.** Kubernetes is a real future goal, but I judged it too large a discipline to take on properly alongside an active job interview timeline. ECS gets me the same core IAM payoff, least privilege task identity, with a lot less operational overhead.
- **No closed loop demo app** (Okta authenticated frontend talking to this ECS backend talking to S3). I think this is a good idea, but it needs an Application Load Balancer, which has a real ongoing monthly cost unlike everything else here, which is either free or billed only while running. Logged as a future enhancement.
- **No AWS Secrets Manager.** Nothing in this project is an actual secret (the bucket name isn't sensitive), so a plain environment variable on the task definition is the right tool. I'd reach for Secrets Manager the moment there's a real secret, but using it here would just be adding complexity for no real benefit.
- **ListBucket left ungated by department.** A fuller ABAC design would also scope `ListBucket` by `s3:prefix`, since right now any department's task role can see filenames across the whole bucket, just never their contents. Noting this here as a known simplification, not something I missed.

## Tech stack

- Terraform (~> 5.0, AWS provider), including a real `terraform import`
- Python 3.13, boto3, python-dotenv
- Docker, minimal `python:3.13-slim` base image
- Amazon ECR
- Amazon ECS (Fargate), serverless container orchestration, ARM64/Graviton
- CloudWatch Logs for remote container log inspection

## Repository structure

```
docker-portfolio/
  stage1/
    app.py           (ABAC verification script, no explicit credentials)
    Dockerfile
    .gitignore       (excludes .env, __pycache__, .vscode)

terraform-portfolio/
  project-2.1/       (ABAC IAM roles + policy, S3 facing)
  project-2.5/       (ECR repository + ECS execution/task roles + task definition)
```

## Future enhancements

- Closed loop demo: an Okta authenticated frontend, backed by this same ECS service, showing the split between human application authorisation and non-human infrastructure authorisation
- s3:prefix scoped ListBucket for full department isolation, including filename visibility
- Kubernetes/EKS port of the same workload identity concept via IRSA, once the current interview cycle is done
- AWS Secrets Manager, if a real secret ever gets introduced
- Image vulnerability scanning on push (scanOnPush), currently disabled by default

## Author

Alex Wills. Built while moving from IT support into cloud and IAM focused security roles.
