from fastapi import APIRouter

from app.api.dependencies import CameraServiceDep, NumberRecognizerDep
from app.api.recognition import latest_recognition
from app.schemas.recognition import RecognitionResponse

router = APIRouter(prefix="/recognition/numbers", tags=["recognition"])


@router.get("/latest", response_model=RecognitionResponse)
def latest_number(camera: CameraServiceDep, recognizer: NumberRecognizerDep) -> RecognitionResponse:
    """Classify the newest frame as a number 0-9. Same rules as /recognition/latest, using the number model.

    Experimental. The model is trained on research-use images and is not signer-independent. Clients must show
    the `verification` and `experimental` fields.
    """
    return latest_recognition(camera, recognizer)
