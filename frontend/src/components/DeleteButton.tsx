import { Button, Modal } from "antd";
import { useState } from "react";

export function DeleteButton({
  title,
  description,
  onConfirm,
}: {
  title: string;
  description: string;
  onConfirm: () => Promise<void>;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        type="link"
        size="small"
        danger
        onClick={(event) => {
          event.stopPropagation();
          setOpen(true);
        }}
      >
        删除
      </Button>
      <Modal
        open={open}
        title={title}
        okText="确认删除"
        cancelText="取消"
        okButtonProps={{ danger: true }}
        onCancel={(event) => {
          event.stopPropagation();
          setOpen(false);
        }}
        onOk={async () => {
          await onConfirm();
          setOpen(false);
        }}
      >
        {description}
      </Modal>
    </>
  );
}
