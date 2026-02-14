import csv
import json
import boto3
from io import StringIO
from datetime import datetime

s3_client = boto3.client('s3')

def lambda_handler(event, context):

    for record in event['Records']:
        try:
            # 1️⃣ Get SQS message body
            sqs_body = record['body']

            # 2️⃣ Convert string body to JSON (this is the S3 event)
            s3_event = json.loads(sqs_body)

            # 3️⃣ Extract S3 info
            bucket_name = s3_event['Records'][0]['s3']['bucket']['name']
            input_file_key = s3_event['Records'][0]['s3']['object']['key']

            print(f"Processing file: {input_file_key}")

            # Only process files inside input/ folder
            if not input_file_key.startswith('input/'):
                print("File not in input/ folder. Skipping.")
                continue

            # 4️⃣ Get file from S3
            response = s3_client.get_object(Bucket=bucket_name, Key=input_file_key)
            file_content = response['Body'].read().decode('utf-8')

            csv_file = StringIO(file_content)
            reader = csv.DictReader(csv_file)

            fieldnames = reader.fieldnames + ['close_pct_change', 'created_at']

            output_csv = StringIO()
            writer = csv.DictWriter(output_csv, fieldnames=fieldnames)
            writer.writeheader()

            for row in reader:

                row['date'] = transform_date(row.get('date', ''))
                row['volume'] = adjust_volume(row.get('volume', '0'))

                try:
                    if float(row.get('low', 0)) == 0:
                        row['low'] = str(
                            (float(row.get('open', 0)) + float(row.get('close', 0))) / 2
                        )
                except:
                    pass

                row['close_pct_change'] = recalculate_pct_change(
                    row.get('open', 0),
                    row.get('close', 0)
                )

                row['created_at'] = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

                writer.writerow(row)

            # 5️⃣ Upload to output/ folder
            output_file_key = input_file_key.replace('input/', 'output/')

            s3_client.put_object(
                Bucket=bucket_name,
                Key=output_file_key,
                Body=output_csv.getvalue()
            )

            print(f"File uploaded to {output_file_key}")

        except Exception as e:
            print(f"Error processing message: {str(e)}")
            raise e  # Let Lambda handle retry via SQS

    return {
        'statusCode': 200,
        'body': json.dumps('Processing complete')
    }


def transform_date(date_str):
    try:
        return datetime.strptime(date_str, '%m/%d/%Y').strftime('%Y-%m-%d')
    except:
        return date_str


def adjust_volume(volume):
    try:
        if int(volume) < 100000:
            return 'N/A'
        return volume
    except:
        return volume


def recalculate_pct_change(open_price, close_price):
    try:
        open_price = float(open_price)
        close_price = float(close_price)

        if open_price == 0:
            return '0'

        return str(((close_price - open_price) / open_price) * 100)
    except:
        return '0'


def clean_time_format(time_str):
    try:
        time_parts = time_str.split(':')
        return f"{time_parts[0].zfill(2)}:{time_parts[1].zfill(2)}"
    except:
        return time_str
