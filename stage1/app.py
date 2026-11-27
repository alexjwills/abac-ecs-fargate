from dotenv import load_dotenv
load_dotenv()

import boto3
import os

bucket_name = os.environ.get("AWS_BUCKET_NAME")

if bucket_name is None:
    print("Error: AWS_BUCKET_NAME environment variable not set")
    exit()

new_s3 = boto3.client("s3")

engineering_response = new_s3.list_objects_v2(Bucket=bucket_name)

# print(response) # raw response, kept for reference

for item in engineering_response["Contents"]:
    print(item["Key"])

try:
    engineering_object = new_s3.get_object(Bucket=bucket_name, Key="finance/Screenshot 2026-09-03 at 11.50.52.png")
    print("Access granted")
except Exception as e:
    print("Access denied:", e)

try:
    engineering_object = new_s3.get_object(Bucket=bucket_name, Key="engineering/")
    print("Access granted")
except Exception as e:
    print("Access denied", e)

try:
    finance_object = new_s3.get_object(Bucket=bucket_name, Key="finance/Screenshot 2026-09-03 at 11.50.52.png")
    print("Access granted")
except Exception as e:
    print("Access denied:", e)