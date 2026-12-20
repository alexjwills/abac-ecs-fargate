# abac-ecs-fargate

A Python container on ECS Fargate that can read S3 objects tagged for its own department and nothing else, with no credentials in the code or the image.

The task role is tagged `department=engineering`. One shared IAM policy allows `s3:GetObject` only when the object's `department` tag matches the caller's. The policy never names a department. The container gets temporary credentials for the task role from ECS when it starts.

Built in September 2026. The infrastructure is Terraform in [terraform-portfolio](https://github.com/alexjwills/terraform-portfolio) (`project-2.5`), and this repo holds the container. I later rebuilt the same test on Azure in [abac-azure-container-apps](https://github.com/alexjwills/abac-azure-container-apps) and ran this image on Kubernetes in [kubernetes-portfolio](https://github.com/alexjwills/kubernetes-portfolio).

## Result

The script lists the bucket, then tries to read three objects. From the running task, signed in as `assumed-role/ecs-task-role/<task-id>`:

| Object | `department` tag | Result |
| --- | --- | --- |
| `finance/...png` | finance | Denied, `AccessDenied` (no identity-based policy allows `s3:GetObject`) |
| `engineering/` | engineering | Granted |
| `finance/...png` again | finance | Denied |

Listing works for every department. See the limitations below.

## How it fits together

```
ECR repository abac-boto3-demo
        |
        v
ECS Fargate task (ARM64, awsvpc)
  execution role: pulls the image, writes to CloudWatch Logs
  task role:      tagged department=engineering, has the ABAC policy
        |
        v
S3 bucket
  engineering/  granted
  finance/      denied
```

The execution role is what ECS uses to start the task. The task role is what the code runs as. Keeping them apart means the app can't pull images or write logs, and the execution role has no access to the data.

## Usage

```bash
cd stage1
docker build -t abac-boto3-demo .
```

The script reads the bucket name from `AWS_BUCKET_NAME`. Locally that came from a `.env` file, which is in `.gitignore` and never copied into the image. To run it on Fargate, push the image to ECR and apply `project-2.5` in terraform-portfolio with your bucket name in `bucket_name`.

## Problems I hit

| Problem | Cause | Fix |
| --- | --- | --- |
| `ListBucket` denied entirely | The policy gave `ListBucket` the object ARN (`bucket/*`). It's a bucket-level action and needs the bucket's own ARN | Split it into its own statement |
| The engineering object denied to the engineering role | It was named `engineering/` but had never been tagged. Names and tags are unrelated in S3 | Tagged it |
| Terraform couldn't create the ECR repository | I'd already made one with the same name by hand | `terraform import` |
| `CannotPullContainerError` on Fargate | The image was arm64, built on my Mac, and Fargate defaults to x86_64 | `runtime_platform` set to ARM64 in the task definition |
| The task crashed after that fix | The image in ECR still had my old `assume_role` code. Editing the local file doesn't change a pushed image | Rebuilt and pushed again |
| `AWS_BUCKET_NAME` missing on Fargate | Locally it came from `.env`. Fargate has no host folder to mount | Set it in the task definition's `environment` block |

## Decisions

- No Secrets Manager, because the bucket name isn't a secret. A plain environment variable is enough.
- ECS before Kubernetes. ECS gave me the task identity with much less to run, and I did Kubernetes next.

## Known limitations

- `ListBucket` isn't limited by department. Every role can see every file name, though not the contents. Scoping it with `s3:prefix` would close that.
- The container runs as root.
- The image is built and pushed by hand, tagged `latest`, and `scanOnPush` is off.

## Layout

```
stage1/
  app.py        the ABAC test
  Dockerfile    python:3.13-slim
  .gitignore    .env, __pycache__, .vscode, .DS_Store
```
